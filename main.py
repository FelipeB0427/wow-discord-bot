import discord
from discord.ext import commands

import os

from dotenv import load_dotenv

from services.database import start_db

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
                    
        self.tree.on_error = self.on_app_command_error

    async def on_app_command_error(self, interaction: discord.Interaction, error: discord.app_commands.AppCommandError):
        comando = interaction.command.name if interaction.command else "Desconhecido"
        print(f"⚠️ Erro no comando /{comando}: {error}")
        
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
        bot.run(TOKEN)