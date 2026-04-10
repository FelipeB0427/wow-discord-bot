import discord
from discord import app_commands
from discord.ext import commands
from services.database import search_active_character, search_characters, set_active_character

class ProfileView(discord.ui.View):
    def __init__(self, characters):
        super().__init__()
        self.characters = characters 
        
        emojis_classes = {
            "Warrior": "⚔️", "Paladin": "🛡️", "Hunter": "🏹", 
            "Rogue": "🗡️", "Priest": "✨", "Death Knight": "💀", 
            "Shaman": "⚡", "Mage": "🔥", "Warlock": "😈", 
            "Monk": "🧘", "Druid": "🐻", "Demon Hunter": "🦇",
            "Evoker": "🐉"
        }
        
        options = []
        for c in characters:
            classe_nome = c.get('class', 'Unknown')
            emoji_classe = emojis_classes.get(classe_nome, "👤")
            
            options.append(
                discord.SelectOption(
                    label=f"{c['name']} - {c['realm'].upper()} ({c.get('region', 'us').upper()})",
                    description=f"Classe: {classe_nome}",
                    emoji=emoji_classe, 
                    value=str(c['id'])
                )
            )

        self.select = discord.ui.Select(placeholder="Selecione seu personagem", options=options[:25]) # Limite de 25 do Discord
        self.select.callback = self.select_callback
        self.add_item(self.select)
    
    async def select_callback(self, interaction: discord.Interaction):
        await set_active_character(str(interaction.user.id), selected_char['name'], selected_char['realm'])

        selected_char = next((c for c in self.characters if c['id'] == char_id), None)
        
        if selected_char:
            # 3. Agora podemos passar o 'realm' (e o que mais precisar) para a função!
            await set_active_character(str(interaction.user.id), char_id, selected_char['realm'])
            
            # Melhoramos a mensagem usando o nome do personagem em vez do ID numérico
            await interaction.response.send_message(f"✅ Personagem principal definido para: **{selected_char['name']}**", ephemeral=True)
        else:
            await interaction.response.send_message("❌ Houve um erro ao selecionar o personagem.", ephemeral=True)

class Profile(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="set_main_character", description="Define seu personagem principal")
    async def set_main_character(self, interaction: discord.Interaction):
        # CORREÇÃO CRÍTICA: Variável local em vez de sobrescrever o módulo discord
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