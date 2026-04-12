import discord
from discord.ext import commands
import os
from dotenv import load_dotenv
from services.database import start_db

# Load environment variables from .env file
load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')

class HopWeiBot(commands.Bot):
    def __init__ ( self ):
        intents = discord.Intents.default()
        intents.message_content = True

        super().__init__(command_prefix='!', intents=intents)

    async def setup_hook(self):
        print("Iniciando o banco de dados...")
        await start_db()

        print("Carregando cogs...")
        for filename in os.listdir('./cogs'):
            if filename.endswith('.py'):
                try:
                    await self.load_extension(f'cogs.{filename[:-3]}')
                    print(f'Cog {filename} carregado com sucesso.')
                except Exception as e:
                    print(f'Erro ao carregar o cog {filename}: {e}')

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
        bot.run(TOKEN)