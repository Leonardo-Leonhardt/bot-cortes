# 🎬 Bot de Cortes Automatizado (PortugaCl1ps)

Pipeline em **Python** e **GitHub Actions** que busca clipes de streams da **Twitch** e da **Kick**, converte para o formato vertical **9:16** (Shorts / Reels / TikTok) com **FFmpeg** e envia o vídeo pronto por um **bot do Telegram**. Roda sozinho na nuvem, a cada hora, sem precisar deixar o computador ligado.

## ✨ Funcionalidades

- **Busca automática de clipes:** consulta a API Helix da Twitch e a API da Kick para pegar os clipes dos últimos 7 dias dos canais configurados, com filtro de visualizações mínimas.
- **Seleção equilibrada:** ordena por visualizações e alterna entre Twitch e Kick até o limite de clipes por execução.
- **Controle de duplicidade:** registra os clipes já enviados em `historico.txt` para não reenviar.
- **Edição vertical (9:16):** baixa o clipe com `yt-dlp` e usa FFmpeg para montar o vídeo 1080x1920, com imagem de fundo sorteada da pasta `fundos/` (ou fundo desfocado do próprio vídeo, se não houver imagens).
- **Envio via Telegram:** manda cada corte pronto para o chat configurado, já com sugestão de legenda para YouTube e TikTok.
- **Execução na nuvem:** agendada de hora em hora (ou manual) pelo GitHub Actions, que também faz commit automático do `historico.txt`.

## 🛠️ Tecnologias

- Python 3.11 (`requests`)
- FFmpeg e yt-dlp
- GitHub Actions (agendamento com cron e GitHub Secrets)
- Twitch Helix API, API da Kick e Telegram Bot API

## 📁 Estrutura

```
bot-cortes/
├── .github/workflows/bot.yml   # Agendamento e execução no GitHub Actions
├── fundos/                     # Imagens de fundo para o vídeo 9:16
├── historico.txt               # IDs dos clipes já enviados
├── main.py                     # Script principal
└── requirements.txt            # Dependências Python
```

## 🚀 Como executar

### Pré-requisitos

- Python 3.9+
- FFmpeg instalado e no PATH
- Um bot do Telegram criado pelo @BotFather
- Uma aplicação registrada no Twitch Developer Console

### Instalação local

```bash
git clone https://github.com/Leonardo-Leonhardt/bot-cortes.git
cd bot-cortes
pip install -r requirements.txt
```

### Variáveis de ambiente / Secrets

Configure como variáveis de ambiente (local) ou em **Settings > Secrets and variables > Actions** (GitHub):

| Variável | Descrição |
|---|---|
| `TWITCH_CLIENT_ID` | Client ID da aplicação na Twitch |
| `TWITCH_CLIENT_SECRET` | Client Secret da aplicação na Twitch |
| `TELEGRAM_BOT_TOKEN` | Token do bot do Telegram |
| `TELEGRAM_CHAT_ID` | ID do chat ou canal que recebe os vídeos |

### Execução manual

```bash
python main.py
```

## ⚙️ Automação com GitHub Actions

O workflow `.github/workflows/bot.yml`:

1. Roda a cada hora (`cron: '45 * * * *'`) ou manualmente em **Actions > Run workflow**.
2. Instala Python, FFmpeg e as dependências.
3. Executa o `main.py` com as credenciais vindas dos Secrets.
4. Faz commit do `historico.txt` atualizado.

## 📄 Licença

Projeto de uso pessoal e educacional. Fique à vontade para estudar e adaptar.
