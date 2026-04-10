# ⚔️ WoW Mythic+ Discord Bot

Um bot de Discord desenvolvido em Python (`discord.py`) projetado para automatizar e organizar a criação de grupos para Masmorras Míticas (Mythic+) no World of Warcraft. 

O bot integra autenticação oficial da Blizzard (OAuth2) e consome a API do Raider.IO para fornecer dados precisos e em tempo real dos jogadores diretamente no Discord.

## ✨ Funcionalidades

* **Autenticação Segura:** Login via Blizzard OAuth2 para garantir que os jogadores são donos dos personagens.
* **Integração Raider.IO:** Puxa automaticamente o Item Level, Classe, Raça e Score IO do candidato.
* **Painel de Controle via DM:** O líder do grupo gerencia candidaturas aceitando ou recusando jogadores diretamente por Mensagem Direta, mantendo o servidor limpo.
* **Criação Dinâmica de Canais:** Criação automática de salas de voz exclusivas para o grupo, com permissões gerenciadas dinamicamente.
* **Sistema Anti-Spam:** Impede que líderes abram múltiplas salas simultâneas ou que candidatos "floodem" o painel de candidaturas.

## 🛠️ Tecnologias Utilizadas

* **Python 3.10+**
* **Bibliotecas:** `discord.py` (Interações e UI), `aiohttp` (Requisições Web e APIs), `aiosqlite` (Banco de Dados Assíncrono), `aiohttp.web` (Servidor local para o Callback da Blizzard).
* **Banco de Dados:** SQLite3

## 🚀 Como instalar e rodar (Self-Hosting)

### 1. Pré-requisitos
* Ter o Python instalado na máquina.
* Criar uma aplicação no [Discord Developer Portal](https://discord.com/developers/applications).
* Criar um Client no [Blizzard Battle.net Developer Portal](https://develop.battle.net/).

### 2. Clonando o Repositório
```bash
git clone [https://github.com/SEU_USUARIO/SEU_REPOSITORIO.git](https://github.com/SEU_USUARIO/SEU_REPOSITORIO.git)
cd SEU_REPOSITORIO
