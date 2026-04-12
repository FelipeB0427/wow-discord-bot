import discord
from discord.ext import commands

import os
import logging
import logging.handlers

import aiohttp

from dotenv import load_dotenv

from services.database import start_db

logger = logging.getLogger('HopWeiBot')
logger.setLevel(logging.INFO)

file_handler = logging.handlers.RotatingFileHandler(
    filename='hopwei_bot.log',
    encoding='utf-8',
    maxBytes=5 * 1024 * 1024,  # 5 MB
    backupCount=5
)

console_handler = logging.StreamHandler()

formatter = logging.Formatter('[{asctime}] [{levelname:<8}] {name}: {message}', datefmt='%Y-%m-%d %H:%M:%S', style='{')
file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)

logger.addHandler(file_handler)
logger.addHandler(console_handler)

load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')

class HopWeiBot(commands.Bot):
    def __init__ ( self ):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix='!', intents=intents)
        self.session: aiohttp.ClientSession = None

    async def setup_hook(self):
        self.session = aiohttp.ClientSession()

        logging.info("Iniciando o banco de dados...")
        await start_db()

        print("Carregando cogs...")
        for filename in os.listdir('./cogs'):
            if filename.endswith('.py'):
                try:
                    await self.load_extension(f'cogs.{filename[:-3]}')
                    logger.info(f'Cog {filename} carregado com sucesso.')
                except Exception as e:
                    logger.error(f'Erro ao carregar o cog {filename}: {e}')
                    
        self.tree.on_error = self.on_app_command_error

    async def close(self):
        if self.session:
            await self.session.close()
        await super().close()

    async def on_app_command_error(self, interaction: discord.Interaction, error: discord.app_commands.AppCommandError):
        comando = interaction.command.name if interaction.command else "Desconhecido"
        logger.error(f"⚠️ Erro no comando /{comando}: {error}")
        
        mensagem_erro = "Oops! Os goblins da engenharia tropeçaram nos cabos. 💥\nOcorreu um erro inesperado. Tente novamente."
        
        if isinstance(error, discord.app_commands.MissingPermissions):
            mensagem_erro = "❌ Você não tem permissão para usar este comando."

        try:
            if interaction.response.is_done():
                await interaction.followup.send(mensagem_erro, ephemeral=True)
            else:
                await interaction.response.send_message(mensagem_erro, ephemeral=True)
        except Exception:
            pass

bot = HopWeiBot()

@bot.event
async def on_ready():
    print("--------")
    print(f'Bot conectado como {bot.user}')
    print("--------")

    try:
        synced = await bot.tree.sync()
        print(f"✅ Sincronizados {len(synced)} comandos de barra (Slash Commands).")
    except Exception as e:
        print(f"❌ Erro ao sincronizar comandos de barra: {e}")

if __name__ == "__main__":
    if TOKEN is None:
        print("❌ Erro: O token do Discord não foi encontrado. Verifique o arquivo .env.")
    else:
        bot.run(TOKEN, log_handler=None)