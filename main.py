import os
import subprocess
import requests
from datetime import datetime, timedelta, timezone
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from tiktok_video_uploader import TikTokUploader

# --- CONFIGURAÇÕES ---
# Coloque o nome de usuário exato dos canais que você quer monitorar
CANAIS_TWITCH = ["alanzoka", "galaxyyk", "mrfalll", "lacteameufii"]
CANAIS_KICK = ["davyjones", "coringa", "gabepeixe", "bistecone", "brabox", "gaules"]

MINIMO_VIEWS = 500
MAX_CLIPES_POR_HORA = 2  # Limita para economizar seus minutos grátis do GitHub
PASTA_SAIDA = "cortes_prontos"
ARQUIVO_HISTORICO = "historico.txt"
ARQUIVO_COOKIES_TIKTOK = "cookies.txt"

os.makedirs(PASTA_SAIDA, exist_ok=True)


def carregar_historico():
    if not os.path.exists(ARQUIVO_HISTORICO):
        return set()
    with open(ARQUIVO_HISTORICO, "r", encoding="utf-8") as f:
        return set(linha.strip() for linha in f if linha.strip())


def salvar_no_historico(clip_id):
    with open(ARQUIVO_HISTORICO, "a", encoding="utf-8") as f:
        f.write(f"{clip_id}\n")


def obter_token_twitch():
    client_id = os.getenv("TWITCH_CLIENT_ID")
    client_secret = os.getenv("TWITCH_CLIENT_SECRET")
    if not client_id or not client_secret:
        print("AVISO: TWITCH_CLIENT_ID ou TWITCH_CLIENT_SECRET não configurados nos Secrets.")
        return None, None

    resp = requests.post("https://id.twitch.tv/oauth2/token", params={
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "client_credentials"
    })
    dados = resp.json()
    if "access_token" not in dados:
        print(f"Erro ao obter token da Twitch: {dados}")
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
        user_resp = requests.get(f"https://api.twitch.tv/helix/users?login={canal.lower()}", headers=headers).json()
        dados = user_resp.get("data", [])
        if not dados:
            print(f"Canal Twitch não encontrado: {canal}")
            continue

        clips_resp = requests.get(
            "https://api.twitch.tv/helix/clips",
            headers=headers,
            params={"broadcaster_id": dados[0]["id"], "started_at": inicio, "first": 20}
        ).json()

        lista = clips_resp.get("data", [])
        print(f"Twitch [{canal}]: {len(lista)} clipes encontrados nas últimas 24h.")

        for clip in lista:
            cid = f"twitch_{clip['id']}"
            if cid not in historico and clip["view_count"] >= MINIMO_VIEWS:
                clipes.append({
                    "id": cid,
                    "titulo": clip["title"],
                    "url": clip["url"],
                    "canal": canal,
                    "views": clip["view_count"]
                })
    return clipes


def buscar_clipes_kick(historico):
    clipes = []
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

    for canal in CANAIS_KICK:
        url = f"https://kick.com/api/v2/channels/{canal}/clips?cursor=0&sort=view&time=day"
        try:
            resp = requests.get(url, headers=headers, timeout=15)
            if resp.status_code != 200:
                continue
            for clip in resp.json().get("clips", [])[:5]:
                cid = f"kick_{clip['id']}"
                views = clip.get("views", 0)
                clip_url = clip.get("clip_url") or f"https://kick.com/{canal}?clip={clip['id']}"
                if cid not in historico and views >= MINIMO_VIEWS:
                    clipes.append({
                        "id": cid,
                        "titulo": clip.get("title", "Corte GTA VI"),
                        "url": clip_url,
                        "canal": canal,
                        "views": views
                    })
        except Exception as e:
            print(f"Erro Kick ({canal}): {e}")
    return clipes


def baixar_e_editar_vertical(clipe):
    arquivo_bruto = f"temp_{clipe['id']}.mp4"
    arquivo_final = os.path.join(PASTA_SAIDA, f"{clipe['id']}.mp4")

    print(f"Baixando [{clipe['canal']}] - {clipe['titulo']}...")
    subprocess.run([
        "yt-dlp", "--socket-timeout", "15",
        "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "-o", arquivo_bruto, clipe["url"]
    ], check=True)

    print("Renderizando em 9:16 (otimizado para CPU)...")
    # Reduz o fundo antes de aplicar blur (6x mais rápido com o mesmo efeito visual)
    filtro_ffmpeg = (
        "[0:v]scale=270:480:force_original_aspect_ratio=increase,"
        "crop=270:480,boxblur=10:2,scale=1080:1920[bg];"
        "[0:v]scale=1080:-2[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2"
    )

    subprocess.run([
        "ffmpeg", "-y", "-i", arquivo_bruto,
        "-filter_complex", filtro_ffmpeg,
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24",
        "-c:a", "aac", "-b:a", "128k",
        arquivo_final
    ], check=True)

    if os.path.exists(arquivo_bruto):
        os.remove(arquivo_bruto)
    return arquivo_final


def postar_youtube_shorts(caminho_video, clipe):
    refresh_token = os.getenv("YT_REFRESH_TOKEN")
    client_id = os.getenv("YT_CLIENT_ID")
    client_secret = os.getenv("YT_CLIENT_SECRET")

    if not all([refresh_token, client_id, client_secret]):
        print("Credenciais do YouTube ainda não configuradas. Pulando upload.")
        return False

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret
    )
    youtube = build("youtube", "v3", credentials=creds)

    titulo_short = f"{clipe['titulo'][:75]} ({clipe['canal']}) #Shorts #GTAVI"
    descricao = f"Corte de {clipe['canal']}.\n\n#Shorts #GTAVI #Clipes"

    body = {
        "snippet": {
            "title": titulo_short,
            "description": descricao,
            "tags": ["Shorts", "GTA VI", "Clipes", clipe["canal"]],
            "categoryId": "20"  # Categoria: Jogos (Gaming)
        },
        "status": {
            "privacyStatus": "public",  # Mude para "private" se quiser revisar antes de publicar
            "selfDeclaredMadeForKids": False
        }
    }

    media = MediaFileUpload(caminho_video, chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = request.execute()
    print(f"Publicado no YouTube Shorts! ID: https://youtube.com/shorts/{response['id']}")
    return True


def postar_tiktok(caminho_video, clipe):
    if not os.path.exists(ARQUIVO_COOKIES_TIKTOK):
        print("Cookies do TikTok (cookies.txt) não encontrados. Pulando upload.")
        return False

    descricao = f"{clipe['titulo'][:90]} ({clipe['canal']}) #GTAVI #Clipes #FYP #{clipe['canal']}"

    try:
        uploader = TikTokUploader(cookies=ARQUIVO_COOKIES_TIKTOK, headless=True)
        resultado = uploader.upload_video(
            filename=caminho_video,
            description=descricao,
            visibility="everyone"  # Mude para "self" se quiser postar como privado
        )
        print(f"Publicado no TikTok! Resultado: {resultado}")
        return True
    except Exception as e:
        print(f"Erro ao publicar no TikTok ({clipe['id']}): {e}")
        return False


def main():
    historico = carregar_historico()
    todos = buscar_clipes_twitch(historico) + buscar_clipes_kick(historico)

    if not todos:
        print("Nenhum clipe novo encontrado.")
        return

    # Ordena pelos mais vistos e pega apenas o limite por hora
    todos.sort(key=lambda x: x["views"], reverse=True)
    selecionados = todos[:MAX_CLIPES_POR_HORA]

    for clipe in selecionados:
        try:
            video_pronto = baixar_e_editar_vertical(clipe)
            yt_ok = postar_youtube_shorts(video_pronto, clipe)
            tt_ok = postar_tiktok(video_pronto, clipe)

            if yt_ok or tt_ok:
                salvar_no_historico(clipe["id"])

            if os.path.exists(video_pronto):
                os.remove(video_pronto)
        except Exception as e:
            print(f"Erro em {clipe['id']}: {e}")


if __name__ == "__main__":
    main()
