import os
import subprocess
import requests
from datetime import datetime, timedelta, timezone
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from playwright.sync_api import sync_playwright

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


def carregar_cookies_netscape(caminho_cookies):
    cookies = []
    with open(caminho_cookies, "r", encoding="utf-8", errors="ignore") as f:
        for linha in f:
            linha = linha.strip()
            if not linha or linha.startswith("#"):
                continue
            partes = linha.split("\t")
            if len(partes) < 7:
                continue
            dominio, _, path, secure, expires, nome, valor = partes[:7]
            if nome.startswith("#HttpOnly_"):
                nome = nome.replace("#HttpOnly_", "", 1)
            cookie = {
                "name": nome,
                "value": valor,
                "domain": dominio,
                "path": path or "/",
                "secure": secure.upper() == "TRUE",
            }
            if expires.isdigit() and int(expires) > 0:
                cookie["expires"] = int(expires)
            cookies.append(cookie)
    return cookies


def postar_youtube_shorts(caminho_video, clipe):
    refresh_token = os.getenv("YT_REFRESH_TOKEN")
    client_id = os.getenv("YT_CLIENT_ID")
    client_secret = os.getenv("YT_CLIENT_SECRET")

    if not all([refresh_token, client_id, client_secret]):
        print("Credenciais do YouTube ainda não configuradas. Pulando upload.")
        return False

    try:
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
    except Exception as e:
        print(f"Erro ao publicar no YouTube Shorts ({clipe['id']}): {e}")
        return False


def postar_tiktok(caminho_video, clipe):
    if not os.path.exists(ARQUIVO_COOKIES_TIKTOK):
        print("Cookies do TikTok (cookies.txt) não encontrados. Pulando upload.")
        return False

    cookies = carregar_cookies_netscape(ARQUIVO_COOKIES_TIKTOK)
    if not cookies:
        print("Nenhum cookie válido encontrado em cookies.txt. Pulando upload.")
        return False

    descricao = f"{clipe['titulo'][:90]} ({clipe['canal']}) #GTAVI #Clipes #FYP #{clipe['canal']}"

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"]
            )
            context = browser.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                )
            )
            context.add_cookies(cookies)
            page = context.new_page()

            print(f"Abrindo TikTok Studio para enviar [{clipe['canal']}]...")
            page.goto("https://www.tiktok.com/tiktokstudio/upload", wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(5000)

            if "/login" in page.url:
                raise RuntimeError("Sessão do TikTok expirada ou inválida (redirecionado para login).")

            file_input = page.locator("input[type='file']").first
            file_input.set_input_files(os.path.abspath(caminho_video))

            # Aguarda o editor de legenda aparecer após o envio do ficheiro
            editor = page.locator("[contenteditable='true']").first
            editor.wait_for(state="visible", timeout=60000)
            editor.click()
            page.keyboard.press("Control+A")
            page.keyboard.press("Backspace")
            page.keyboard.type(descricao, delay=20)

            # Aguarda o processamento inicial do vídeo antes de clicar em publicar
            page.wait_for_timeout(12000)

            botao_post = page.get_by_role("button", name="Post").or_(
                page.get_by_role("button", name="Publicar")
            ).last
            botao_post.wait_for(state="visible", timeout=30000)
            botao_post.click()

            page.wait_for_timeout(8000)
            print(f"Fluxo de publicação no TikTok enviado para {clipe['id']}.")
            browser.close()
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
        video_pronto = None
        try:
            video_pronto = baixar_e_editar_vertical(clipe)
            yt_ok = postar_youtube_shorts(video_pronto, clipe)
            tt_ok = postar_tiktok(video_pronto, clipe)

            if yt_ok or tt_ok:
                salvar_no_historico(clipe["id"])
        except Exception as e:
            print(f"Erro em {clipe['id']}: {e}")
        finally:
            if video_pronto and os.path.exists(video_pronto):
                os.remove(video_pronto)


if __name__ == "__main__":
    main()
