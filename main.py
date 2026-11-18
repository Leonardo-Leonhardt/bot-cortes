import os
import subprocess
import requests
from datetime import datetime, timedelta, timezone

# --- CONFIGURAÇÕES ---
# Coloque o nome de usuário exato dos canais que você quer monitorar
CANAIS_TWITCH = ["gaules", "alanzoka", "loud_coringa"]
CANAIS_KICK = ["westcol", "xqc", "adinross"]

MINIMO_VIEWS = 500  # Só pega clipes que já tiveram um mínimo de visualizações
PASTA_SAIDA = "cortes_prontos"
ARQUIVO_HISTORICO = "historico.txt"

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
        print("Credenciais da Twitch não configuradas nos Secrets.")
        return None, None

    url = "https://id.twitch.tv/oauth2/token"
    resp = requests.post(url, params={
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "client_credentials"
    })
    return resp.json().get("access_token"), client_id


def buscar_clipes_twitch(historico):
    token, client_id = obter_token_twitch()
    if not token:
        return []

    headers = {
        "Client-ID": client_id,
        "Authorization": f"Bearer {token}"
    }
    clipes_encontrados = []
    # Busca clipes criados nas últimas 2 horas
    inicio = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()

    for canal in CANAIS_TWITCH:
        user_resp = requests.get(
            f"https://api.twitch.tv/helix/users?login={canal}",
            headers=headers
        ).json()
        dados_user = user_resp.get("data", [])
        if not dados_user:
            continue

        broadcaster_id = dados_user[0]["id"]
        clips_resp = requests.get(
            "https://api.twitch.tv/helix/clips",
            headers=headers,
            params={
                "broadcaster_id": broadcaster_id,
                "started_at": inicio,
                "first": 5
            }
        ).json()

        for clip in clips_resp.get("data", []):
            cid = f"twitch_{clip['id']}"
            if cid not in historico and clip["view_count"] >= MINIMO_VIEWS:
                clipes_encontrados.append({
                    "id": cid,
                    "titulo": clip["title"],
                    "url": clip["url"],
                    "canal": canal
                })

    return clipes_encontrados


def buscar_clipes_kick(historico):
    clipes_encontrados = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Accept": "application/json"
    }

    for canal in CANAIS_KICK:
        url = f"https://kick.com/api/v2/channels/{canal}/clips?cursor=0&sort=view&time=day"
        try:
            resp = requests.get(url, headers=headers, timeout=15)
            if resp.status_code != 200:
                print(f"Aviso: Kick bloqueou ou não achou o canal {canal} (Status {resp.status_code})")
                continue

            clips = resp.json().get("clips", [])[:5]
            for clip in clips:
                cid = f"kick_{clip['id']}"
                views = clip.get("views", 0)
                clip_url = clip.get("clip_url") or f"https://kick.com/{canal}?clip={clip['id']}"
                if cid not in historico and views >= MINIMO_VIEWS:
                    clipes_encontrados.append({
                        "id": cid,
                        "titulo": clip.get("title", "Corte Kick"),
                        "url": clip_url,
                        "canal": canal
                    })
        except Exception as e:
            print(f"Erro ao consultar Kick ({canal}): {e}")

    return clipes_encontrados


def baixar_e_editar_vertical(clipe):
    arquivo_bruto = f"temp_{clipe['id']}.mp4"
    arquivo_final = os.path.join(PASTA_SAIDA, f"{clipe['id']}.mp4")

    print(f"Baixando [{clipe['canal']}] - {clipe['titulo']}...")
    cmd_download = [
        "yt-dlp",
        "-f", "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "-o", arquivo_bruto,
        clipe["url"]
    ]
    subprocess.run(cmd_download, check=True)

    print(f"Convertendo para 9:16 (1080x1920) com fundo desfocado...")
    # Cria fundo 1080x1920 ampliado com blur + vídeo original centralizado por cima
    filtro_ffmpeg = (
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,boxblur=20:5[bg];"
        "[0:v]scale=1080:-2[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2"
    )

    cmd_ffmpeg = [
        "ffmpeg", "-y",
        "-i", arquivo_bruto,
        "-filter_complex", filtro_ffmpeg,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k",
        arquivo_final
    ]
    subprocess.run(cmd_ffmpeg, check=True)

    if os.path.exists(arquivo_bruto):
        os.remove(arquivo_bruto)

    return arquivo_final


def main():
    historico = carregar_historico()
    todos_clipes = buscar_clipes_twitch(historico) + buscar_clipes_kick(historico)

    if not todos_clipes:
        print("Nenhum clipe novo encontrado nesta execução.")
        return

    for clipe in todos_clipes:
        try:
            video_pronto = baixar_e_editar_vertical(clipe)
            print(f"Sucesso! Vídeo gerado em: {video_pronto}")
            # AQUI entra a chamada para a API do YouTube Shorts / TikTok
            salvar_no_historico(clipe["id"])
        except Exception as e:
            print(f"Erro ao processar {clipe['id']}: {e}")


if __name__ == "__main__":
    main()