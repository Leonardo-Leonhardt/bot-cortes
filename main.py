import os
import random
import subprocess
from datetime import datetime, timedelta, timezone
import requests

# ==========================================
# CONFIGURAÇÕES GERAIS
# ==========================================
CANAIS_TWITCH = ["alanzoka", "gaules", "paulinholol", "mount", "f0rsakenwow", "calango", "cellbit", "coreano","oldmanspacca","galaxyyk","nuuhfps","blackoutz","forever","xarola_","fer","brnwowzk1","thedarkness","skipnho","smzinho","casimito", "tck10", "snopey", "rakin", "zigueira", "dona", "thimagroo", "bisteconee", "paulinholokobr", "suetam1v4", "yayahuz", "ricfazeres", "zorlakoka"]
CANAIS_KICK = ["gabepeixe", "bistecone", "brabox", "gaules", "coringa", "tck10","piuzinho","baianotv","minerva","olkabone", "renatogarcia", "thiagosemt","tixinhadois","kipins", "elgatowin","jonvlogs","gordaons", "fontinnelerj"]

MINIMO_VIEWS = 100
MINIMO_VIEWS_KICK = 20
MAX_CLIPES_POR_HORA = 4
ARQUIVO_HISTORICO = "historico.txt"

FUNDOS_DISPONIVEIS = [
    "fundos/fundo1.jpg",
    "fundos/fundo2.jpg",
    "fundos/fundo3.jpg",
    "fundos/fundo4.jpg",
    "fundos/fundo5.jpg",
]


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
    inicio = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")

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
        log(f"Twitch [{canal}]: {len(lista)} clipes encontrados nos últimos 7 dias.")

        for clip in lista:
            cid = f"twitch_{clip['id']}"
            if cid not in historico and clip["view_count"] >= MINIMO_VIEWS:
                clipes.append(
                    {
                        "id": cid,
                        "plataforma": "twitch",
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
                f"https://kick.com/api/v2/channels/{canal.lower()}/clips?cursor=0&sort=view&time=week",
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
                if cid not in historico and views >= MINIMO_VIEWS_KICK and video_url:
                    clipes.append(
                        {
                            "id": cid,
                            "plataforma": "kick",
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
# SELEÇÃO EQUILIBRADA (TWITCH + KICK)
# ==========================================
def selecionar_clipes_equilibrados(clipes_twitch, clipes_kick, limite):
    twitch_ordenados = sorted(clipes_twitch, key=lambda c: c["views"], reverse=True)
    kick_ordenados = sorted(clipes_kick, key=lambda c: c["views"], reverse=True)

    selecionados = []
    idx_tw = 0
    idx_kk = 0
    turno_twitch = True

    while len(selecionados) < limite and (idx_tw < len(twitch_ordenados) or idx_kk < len(kick_ordenados)):
        if turno_twitch:
            if idx_tw < len(twitch_ordenados):
                selecionados.append(twitch_ordenados[idx_tw])
                idx_tw += 1
            elif idx_kk < len(kick_ordenados):
                selecionados.append(kick_ordenados[idx_kk])
                idx_kk += 1
        else:
            if idx_kk < len(kick_ordenados):
                selecionados.append(kick_ordenados[idx_kk])
                idx_kk += 1
            elif idx_tw < len(twitch_ordenados):
                selecionados.append(twitch_ordenados[idx_tw])
                idx_tw += 1

        turno_twitch = not turno_twitch

    return selecionados


# ==========================================
# ESCOLHA DE IMAGEM DE FUNDO
# ==========================================
def escolher_fundo():
    existentes = [caminho for caminho in FUNDOS_DISPONIVEIS if os.path.exists(caminho)]
    if not existentes:
        return None
    return random.choice(existentes)


# ==========================================
# MONTAGEM DO FILTRO FFMPEG
# ==========================================
def montar_filtro_ffmpeg(tem_imagem_fundo):
    if tem_imagem_fundo:
        base_bg = (
            "[1:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920[bg];"
        )
    else:
        base_bg = (
            "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,boxblur=24:12,eq=brightness=-0.04:saturation=1.05[bg];"
        )

    base_fg = "[0:v]scale=1080:-2,unsharp=3:3:0.5:3:3:0.0[fg];"
    return f"{base_bg}{base_fg}[bg][fg]overlay=(W-w)/2:(H-h)/2"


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

    fundo_escolhido = escolher_fundo()
    tem_fundo = fundo_escolhido is not None
    if tem_fundo:
        log(f"Usando fundo: {fundo_escolhido}")
    else:
        log("AVISO: Nenhuma imagem encontrada em fundos/. Usando fundo desfocado padrão.")

    filtro_ffmpeg = montar_filtro_ffmpeg(tem_fundo)

    cmd_ffmpeg = ["ffmpeg", "-y", "-i", arquivo_bruto]
    if tem_fundo:
        cmd_ffmpeg.extend(["-loop", "1", "-i", fundo_escolhido])

    cmd_ffmpeg.extend(
        [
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
            "-shortest",
            arquivo_final,
        ]
    )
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

    clipes_twitch = buscar_clipes_twitch(historico)
    clipes_kick = buscar_clipes_kick(historico)
    log(f"Elegíveis -> Twitch: {len(clipes_twitch)} | Kick: {len(clipes_kick)}")

    selecionados = selecionar_clipes_equilibrados(clipes_twitch, clipes_kick, MAX_CLIPES_POR_HORA)
    log(f"Total selecionados para processar: {len(selecionados)}")

    if not selecionados:
        log("Nenhum clipe novo encontrado.")
        return

    for clipe in selecionados:
        log(f"\nProcessando: [{clipe['plataforma'].upper()} - {clipe['canal']}] {clipe['titulo']} ({clipe['views']} views)")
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
