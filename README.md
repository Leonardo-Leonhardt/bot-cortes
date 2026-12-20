🎬 Bot de Cortes Automatizado (PortugaCl1ps)

Pipeline automatizado em Python e GitHub Actions para capturar clipes de streams (Twitch / Kick), formatá-los automaticamente para o padrão vertical 9:16 (Shorts / Reels / TikTok) utilizando FFmpeg com imagens de fundo personalizadas e enviá-los diretamente via bot do Telegram.

✨ Funcionalidades

Busca Automática de Clipes: Identifica novos clipes recentes de canais configurados.

Controle de Duplicidade: Mantém registro dos clipes já processados através do arquivo historico.txt para evitar reenvios.

Edição Vertical (9:16): Utiliza FFmpeg para adaptar o vídeo horizontal ao formato vertical, aplicando fundos personalizados da pasta fundos/.

Envio via Telegram: Dispara o corte pronto diretamente para o chat/canal configurado via Telegram Bot API.

Execução na Nuvem (CI/CD): Roda de forma agendada ou manual pelo GitHub Actions (.github/workflows/bot.yml), sem precisar deixar o computador ligado.

📁 Estrutura do Projeto

bot-cortes-main/
├── .github/
│   └── workflows/
│       └── bot.yml          # Workflow do GitHub Actions (agendamento e execução)
├── fundos/
│   ├── fundo1.jpg           # Imagens de fundo para composição do vídeo 9:16
│   ├── fundo2.jpg
│   ├── fundo3.jpg
│   ├── fundo4.jpg
│   └── fundo5.jpg
├── historico.txt            # Registro de IDs/links dos clipes já enviados
├── main.py                  # Script principal do bot
└── requirements.txt         # Dependências Python do projeto

🛠️ Tecnologias Utilizadas

Python 3

FFmpeg (processamento e renderização de vídeo)

GitHub Actions (automação e agendamento na nuvem)

Telegram Bot API (entrega dos vídeos prontos)

🚀 Como Configurar e Executar

1. Pré-requisitos

Python 3.9+ instalado

FFmpeg instalado e adicionado ao PATH do sistema

Um bot criado no Telegram (via @BotFather)

2. Instalação Local

Clone o repositório e instale as dependências:

git clone https://github.com/SEU-USUARIO/bot-cortes.git
cd bot-cortes
pip install -r requirements.txt

3. Variáveis de Ambiente / Secrets

Configure suas credenciais (como variáveis de ambiente localmente ou em Settings > Secrets and variables > Actions no GitHub):

TELEGRAM_TOKEN — Token do seu bot do Telegram

TELEGRAM_CHAT_ID — ID do chat ou canal onde os vídeos serão enviados

(Adicione aqui outras chaves/IDs usados no seu main.py, como TWITCH_CLIENT_ID e TWITCH_CLIENT_SECRET, caso utilize)

4. Executando Manualmente

python main.py

⚙️ Automação com GitHub Actions

O arquivo .github/workflows/bot.yml gerencia a execução automática do bot:

Instala o Python, as dependências de requirements.txt e o FFmpeg.

Executa main.py.

Atualiza e faz commit automático do historico.txt no repositório para manter o registro de clipes já processados.

Você também pode disparar o fluxo manualmente na aba Actions do repositório clicando em Run workflow.

📄 Licença

Este projeto é de uso pessoal e educacional. Sinta-se à vontade para estudar e adaptar conforme sua necessidade.
