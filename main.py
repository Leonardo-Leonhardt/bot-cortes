import os
import subprocess
from datetime import datetime, timedelta, timezone
import requests
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

# ==========================================
# CONFIGURAÇÕES GERAIS
# ==========================================
CANAIS_TWITCH = ["alanzoka", "gaules", "loud_coringa", "paulinholol"]
CANAIS_KICK = ["gabepeixe", "bistecone", "brabox", "gaules"]

MINIMO_VIEWS = 100
MAX_CLIPES_POR_HORA = 2
ARQUIVO_HISTORICO = "historico.txt"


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

    filtro_ffmpeg = (
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,boxblur=20:10[bg];"
        "[0:v]scale=1080:-2[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2"
    )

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
        "fast",
        "-crf",
        "23",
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
# MONTAGEM DE TÍTULOS E LEGENDAS
# ==========================================
def montar_textos_clipe(clipe):
    canal = clipe["canal"]
    titulo_limpo = clipe["titulo"].strip()

    titulo_yt = f"{titulo_limpo[:75]} | {canal} #Shorts"
    desc_yt = f"{titulo_limpo} - Clipe de {canal}\n\n#Shorts #Clips #{canal} #Gaming"
    legenda_tiktok = f"{titulo_limpo} | {canal} #cortes #clips #{canal} #gaming #viral"

    return titulo_yt, desc_yt, legenda_tiktok


# ==========================================
# UPLOAD YOUTUBE SHORTS
# ==========================================
def postar_youtube_shorts(caminho_video, clipe):
    client_id = os.getenv("YT_CLIENT_ID")
    client_secret = os.getenv("YT_CLIENT_SECRET")
    refresh_token = os.getenv("YT_REFRESH_TOKEN")

    if not all([client_id, client_secret, refresh_token]):
        log("YouTube: Secrets não configurados, pulando upload.")
        return False

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
    )

    youtube = build("youtube", "v3", credentials=creds)
    titulo_short, desc_yt, _ = montar_textos_clipe(clipe)

    body = {
        "snippet": {
            "title": titulo_short,
            "description": desc_yt,
            "tags": ["Shorts", "Clips", clipe["canal"], "Gaming"],
            "categoryId": "20",
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(caminho_video, chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        _, response = request.next_chunk()

    log(f"YouTube Shorts publicado! Video ID: {response.get('id')}")
    return True


# ==========================================
# UPLOAD TIKTOK (RASCUNHO / SANDBOX)
# ==========================================
def obter_access_token_tiktok():
    client_key = os.getenv("TIKTOK_CLIENT_KEY")
    client_secret = os.getenv("TIKTOK_CLIENT_SECRET")
    refresh_token = os.getenv("TIKTOK_REFRESH_TOKEN")

    if not all([client_key, client_secret, refresh_token]):
        log("TikTok: Secrets não configurados, pulando envio.")
        return None

    resp = requests.post(
        "https://open.tiktokapis.com/v2/oauth/token/",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "client_key": client_key,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        timeout=30,
    )
    dados = resp.json()
    if "access_token" not in dados:
        log(f"Erro ao renovar token do TikTok: {dados}")
        return None

    return dados["access_token"]


def postar_rascunho_tiktok(caminho_video):
    access_token = obter_access_token_tiktok()
    if not access_token:
        return False

    tamanho_bytes = os.path.getsize(caminho_video)

    init_resp = requests.post(
        "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/",
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        json={
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": tamanho_bytes,
                "chunk_size": tamanho_bytes,
                "total_chunk_count": 1,
            }
        },
        timeout=30,
    )
    init_dados = init_resp.json()

    if init_dados.get("error", {}).get("code") != "ok":
        log(f"Erro ao iniciar upload no TikTok: {init_dados}")
        return False

    upload_url = init_dados["data"]["upload_url"]
    publish_id = init_dados["data"]["publish_id"]

    with open(caminho_video, "rb") as arquivo:
        video_bytes = arquivo.read()

    upload_resp = requests.put(
        upload_url,
        headers={
            "Content-Range": f"bytes 0-{tamanho_bytes - 1}/{tamanho_bytes}",
            "Content-Type": "video/mp4",
        },
        data=video_bytes,
        timeout=120,
    )

    if upload_resp.status_code in (200, 201, 204):
        log(f"Enviado para rascunhos do TikTok! Publish ID: {publish_id}")
        return True

    log(f"Erro ao enviar bytes para o TikTok: {upload_resp.status_code} - {upload_resp.text}")
    return False


# ==========================================
# ENVIO PARA TELEGRAM (VÍDEO + LEGENDAS)
# ==========================================
def enviar_telegram(caminho_video, clipe):
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not bot_token or not chat_id:
        log("Telegram: Secrets não configurados, pulando envio.")
        return False

    titulo_yt, desc_yt, legenda_tiktok = montar_textos_clipe(clipe)

    legenda_video = (
        f"YouTube: {titulo_yt}\n"
        f"Descrição YT: {desc_yt}\n"
        f"TikTok: {legenda_tiktok}"
    )[:1024]

    with open(caminho_video, "rb") as f_video:
        resp_video = requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendVideo",
            data={
                "chat_id": chat_id,
                "caption": legenda_video,
                "supports_streaming": "true",
            },
            files={"video": f_video},
            timeout=180,
        )

    if resp_video.status_code != 200:
        log(f"Erro ao enviar vídeo no Telegram: {resp_video.status_code} - {resp_video.text}")
        return False

    # Mensagem extra de texto facilita copiar no PC ou celular sem abrir o player de vídeo
    mensagem_copiar = (
        f"Canal: {clipe['canal']} ({clipe['views']} views)\n\n"
        f"YouTube: {titulo_yt}\n"
        f"Descrição YT: {desc_yt}\n\n"
        f"TikTok: {legenda_tiktok}"
    )

    resp_msg = requests.post(
        f"https://api.telegram.org/bot{bot_token}/sendMessage",
        data={
            "chat_id": chat_id,
            "text": mensagem_copiar,
        },
        timeout=30,
    )

    if resp_msg.status_code == 200:
        log("Enviado para o Telegram (vídeo com legenda + texto para copiar)!")
        return True

    log(f"Aviso ao enviar mensagem no Telegram: {resp_msg.status_code} - {resp_msg.text}")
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
        yt_ok = False
        tt_ok = False
        tg_ok = False
        try:
            caminho_video = baixar_e_editar_clipe(clipe)

            try:
                yt_ok = postar_youtube_shorts(caminho_video, clipe)
            except Exception as e_yt:
                log(f"Aviso YouTube em {clipe['id']}: {e_yt}")

            try:
                tt_ok = postar_rascunho_tiktok(caminho_video)
            except Exception as e_tt:
                log(f"Aviso TikTok em {clipe['id']}: {e_tt}")

            try:
                tg_ok = enviar_telegram(caminho_video, clipe)
            except Exception as e_tg:
                log(f"Aviso Telegram em {clipe['id']}: {e_tg}")

            if yt_ok or tt_ok or tg_ok:
                salvar_no_historico(clipe["id"])
        except Exception as e:
            log(f"Falha ao baixar/editar {clipe['id']}: {e}")
        finally:
            if caminho_video and os.path.exists(caminho_video):
                os.remove(caminho_video)


if __name__ == "__main__":
    main()
