import os
import subprocess
from datetime import datetime, timedelta, timezone
import requests

# ==========================================
# CONFIGURAÇÕES GERAIS
# ==========================================
CANAIS_TWITCH = ["alanzoka", "mount", "f0rsakenwow", "calango"]
CANAIS_KICK = ["coringa", "gabepeixe", "bistecone", "gaules", "brabox"]

MINIMO_VIEWS = 100
MAX_CLIPES_POR_HORA = 3
ARQUIVO_HISTORICO = "historico.txt"

# Coordenadas proporcionais (0.0 a 1.0) baseadas nas capturas de cada streamer:
# x, y = canto superior esquerdo do recorte no frame original
# w, h = largura e altura do recorte no frame original
# cam_w = largura da webcam na tela final 1080x1920
# cam_bottom = distância da base da tela (1920px) até a base da webcam
CONFIG_WEBCAM_CANAIS = {
    "coringa": {
        "x": 0.002,
        "y": 0.125,
        "w": 0.335,
        "h": 0.265,
        "cam_w": 580,
        "cam_bottom": 210,
    },
    "gabepeixe": {
        "x": 0.762,
        "y": 0.012,
        "w": 0.236,
        "h": 0.280,
        "cam_w": 520,
        "cam_bottom": 220,
    },
    "bistecone": {
        "x": 0.790,
        "y": 0.140,
        "w": 0.208,
        "h": 0.228,
        "cam_w": 520,
        "cam_bottom": 220,
    },
    "gaules": {
        "x": 0.782,
        "y": 0.303,
        "w": 0.215,
        "h": 0.260,
        "cam_w": 520,
        "cam_bottom": 220,
    },
   "brabox": {
        "x": 0.745,
        "y": 0.185,
        "w": 0.253,
        "h": 0.235,
        "cam_w": 540,
        "cam_bottom": 220,
    },
    "alanzoka": {
        "x": 0.772,
        "y": 0.453,
        "w": 0.226,
        "h": 0.292,
        "cam_w": 540,
        "cam_bottom": 220,
    },
    "mount": {
        "x": 0.002,
        "y": 0.062,
        "w": 0.228,
        "h": 0.260,
        "cam_w": 520,
        "cam_bottom": 220,
    },
    "f0rsakenwow": {
        "x": 0.762,
        "y": 0.155,
        "w": 0.236,
        "h": 0.288,
        "cam_w": 520,
        "cam_bottom": 220,
    },
    "calango": {
        "x": 0.720,
        "y": 0.365,
        "w": 0.278,
        "h": 0.268,
        "cam_w": 540,
        "cam_bottom": 220,
    },
}


def log(msg):
    print(msg, flush=True)


# ==========================================
# HISTÓRICO DE CLIPES PROCESSADOS
# ==========================================
def carregar_historico():
    if not os.path.exists(ARQUIVO_HISTORICO):
        return set()
    with open(ARQUIVO_HISTORICO, "r", encoding="utf-8") as f:
        return {linha.strip() for linha in f if linha.strip()}


def salvar_no_historico(clipe_id):
    with open(ARQUIVO_HISTORICO, "a", encoding="utf-8") as f:
        f.write(f"{clipe_id}\n")


# ==========================================
# BUSCA DE CLIPES - TWITCH
# ==========================================
def obter_token_twitch():
    client_id = os.getenv("TWITCH_CLIENT_ID")
    client_secret = os.getenv("TWITCH_CLIENT_SECRET")
    if not client_id or not client_secret:
        log("AVISO: TWITCH_CLIENT_ID ou TWITCH_CLIENT_SECRET não configurados.")
        return None, None

    resp = requests.post(
        "https://id.twitch.tv/oauth2/token",
        params={
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "client_credentials",
        },
        timeout=30,
    )
    dados = resp.json()
    if "access_token" not in dados:
        log(f"Erro ao obter token da Twitch: {dados}")
        return None, None

    return dados["access_token"], client_id


def buscar_clipes_twitch(historico):
    token, client_id = obter_token_twitch()
    if not token:
        return []

    headers = {"Client-ID": client_id, "Authorization": f"Bearer {token}"}
    clipes = []
    inicio = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")

    for canal in CANAIS_TWITCH:
        user_resp = requests.get(
            f"https://api.twitch.tv/helix/users?login={canal.lower()}",
            headers=headers,
            timeout=30,
        ).json()
        dados = user_resp.get("data", [])
        if not dados:
            log(f"Canal Twitch não encontrado: {canal}")
            continue

        clips_resp = requests.get(
            "https://api.twitch.tv/helix/clips",
            headers=headers,
            params={
                "broadcaster_id": dados[0]["id"],
                "started_at": inicio,
                "first": 20,
            },
            timeout=30,
        ).json()

        lista = clips_resp.get("data", [])
        log(f"Twitch [{canal}]: {len(lista)} clipes encontrados nas últimas 24h.")

        for clip in lista:
            cid = f"twitch_{clip['id']}"
            if cid not in historico and clip["view_count"] >= MINIMO_VIEWS:
                clipes.append(
                    {
                        "id": cid,
                        "titulo": clip["title"],
                        "url": clip["url"],
                        "canal": canal,
                        "views": clip["view_count"],
                    }
                )
    return clipes


# ==========================================
# BUSCA DE CLIPES - KICK
# ==========================================
def buscar_clipes_kick(historico):
    clipes = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
    }

    for canal in CANAIS_KICK:
        try:
            resp = requests.get(
                f"https://kick.com/api/v2/channels/{canal.lower()}/clips?cursor=0&sort=view&time=day",
                headers=headers,
                timeout=30,
            )
            if resp.status_code != 200:
                log(f"Kick [{canal}]: status {resp.status_code}")
                continue

            lista = resp.json().get("clips", [])[:20]
            log(f"Kick [{canal}]: {len(lista)} clipes encontrados.")

            for clip in lista:
                cid = f"kick_{clip['id']}"
                views = clip.get("views", 0)
                video_url = clip.get("video_url") or clip.get("clip_url")
                if cid not in historico and views >= MINIMO_VIEWS and video_url:
                    clipes.append(
                        {
                            "id": cid,
                            "titulo": clip.get("title", f"Clipe {canal}"),
                            "url": video_url,
                            "canal": canal,
                            "views": views,
                        }
                    )
        except Exception as e:
            log(f"Erro ao buscar clipes na Kick [{canal}]: {e}")

    return clipes


# ==========================================
# MONTAGEM DO FILTRO FFMPEG POR CANAL
# ==========================================
def montar_filtro_ffmpeg(canal):
    base_bg = (
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,boxblur=24:12,eq=brightness=-0.04:saturation=1.05[bg];"
    )
    base_fg = "[0:v]scale=1080:-2,unsharp=3:3:0.5:3:3:0.0[fg];"

    cfg = CONFIG_WEBCAM_CANAIS.get(canal.lower())
    if not cfg:
        return f"{base_bg}{base_fg}[bg][fg]overlay=(W-w)/2:(H-h)/2"

    crop_w = f"iw*{cfg['w']}"
    crop_h = f"ih*{cfg['h']}"
    crop_x = f"iw*{cfg['x']}"
    crop_y = f"ih*{cfg['y']}"
    cam_w = cfg["cam_w"]
    cam_y = f"H-h-{cfg['cam_bottom']}"

    cam_chain = (
        f"[0:v]crop={crop_w}:{crop_h}:{crop_x}:{crop_y},"
        f"scale={cam_w}:-2,unsharp=3:3:0.5:3:3:0.0[cam];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2-110[mid];"
        f"[mid][cam]overlay=(W-w)/2:{cam_y}"
    )
    return f"{base_bg}{base_fg}{cam_chain}"


# ==========================================
# DOWNLOAD E EDIÇÃO VERTICAL (9:16)
# ==========================================
def baixar_e_editar_clipe(clipe):
    arquivo_bruto = f"temp_{clipe['id']}_raw.mp4"
    arquivo_final = f"temp_{clipe['id']}_9x16.mp4"

    cmd_download = [
        "yt-dlp",
        "-f",
        "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "--merge-output-format",
        "mp4",
        "-o",
        arquivo_bruto,
        clipe["url"],
    ]
    subprocess.run(cmd_download, check=True)

    filtro_ffmpeg = montar_filtro_ffmpeg(clipe["canal"])

    cmd_ffmpeg = [
        "ffmpeg",
        "-y",
        "-i",
        arquivo_bruto,
        "-filter_complex",
        filtro_ffmpeg,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        arquivo_final,
    ]
    subprocess.run(cmd_ffmpeg, check=True)

    if os.path.exists(arquivo_bruto):
        os.remove(arquivo_bruto)

    return arquivo_final


# ==========================================
# ENVIO PARA TELEGRAM (1 MENSAGEM POR VÍDEO)
# ==========================================
def enviar_telegram(caminho_video, clipe):
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not bot_token or not chat_id:
        log("Telegram: Secrets TELEGRAM_BOT_TOKEN ou TELEGRAM_CHAT_ID não configurados.")
        return False

    canal = clipe["canal"]
    titulo_limpo = clipe["titulo"].strip()

    legenda_yt = f"{titulo_limpo[:75]} | {canal} #Shorts"
    legenda_tt = f"{titulo_limpo} | {canal} #cortes #clips #{canal} #gaming #viral"

    caption = (
        f"YouTube: {legenda_yt}\n"
        f"TikTok: {legenda_tt}"
    )[:1024]

    with open(caminho_video, "rb") as f_video:
        resp_video = requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendVideo",
            data={
                "chat_id": chat_id,
                "caption": caption,
                "supports_streaming": "true",
            },
            files={"video": f_video},
            timeout=180,
        )

    if resp_video.status_code != 200:
        log(f"Erro ao enviar vídeo no Telegram: {resp_video.status_code} - {resp_video.text}")
        return False

    log("Enviado para o Telegram!")
    return True


# ==========================================
# FLUXO PRINCIPAL
# ==========================================
def main():
    log("Iniciando bot de cortes...")
    historico = carregar_historico()
    log(f"Histórico carregado com {len(historico)} clipes.")

    clipes = buscar_clipes_twitch(historico) + buscar_clipes_kick(historico)
    log(f"Total de clipes novos elegíveis: {len(clipes)}")

    if not clipes:
        log("Nenhum clipe novo encontrado.")
        return

    clipes.sort(key=lambda c: c["views"], reverse=True)
    selecionados = clipes[:MAX_CLIPES_POR_HORA]

    for clipe in selecionados:
        log(f"\nProcessando: [{clipe['canal']}] {clipe['titulo']} ({clipe['views']} views)")
        caminho_video = None
        try:
            caminho_video = baixar_e_editar_clipe(clipe)
            if enviar_telegram(caminho_video, clipe):
                salvar_no_historico(clipe["id"])
        except Exception as e:
            log(f"Falha ao processar {clipe['id']}: {e}")
        finally:
            if caminho_video and os.path.exists(caminho_video):
                os.remove(caminho_video)


if __name__ == "__main__":
    main()
