import discord
from discord import app_commands
from discord.ext import commands

from services.database import search_active_character, search_characters

from views.profile_views import ProfileView

class Profile(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="set_main_character", description="Define seu personagem principal")
    async def set_main_character(self, interaction: discord.Interaction):
        discord_id = str(interaction.user.id) 
        
        characters = await search_characters(discord_id)
        default_char = await search_active_character(discord_id)

        if not characters:
            return await interaction.response.send_message("❌ Nenhum personagem encontrado. Use o comando /register para autenticar sua conta Blizzard.", ephemeral=True)
        
        embed = discord.Embed(title="👤 Seu Perfil de Jogador", color=discord.Color.green())

        if default_char:
            embed.description = f"**Personagem Principal Atual:**\n{default_char['name']} ({default_char['realm'].upper()}) - {default_char['class']}"
        else:
            embed.description = "Você ainda não definiu um personagem principal.\nExibindo somente os personagens no nível 90."

        view = ProfileView(characters)
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

async def setup(bot):
    await bot.add_cog(Profile(bot))