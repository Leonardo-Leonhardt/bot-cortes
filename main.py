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
        print("AVISO: TWITCH_CLIENT_ID ou TWITCH_CLIENT_SECRET não configurados.")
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
        user_resp = requests.get(
            f"https://api.twitch.tv/helix/users?login={canal.lower()}",
            headers=headers,
            timeout=30,
        ).json()
        dados = user_resp.get
