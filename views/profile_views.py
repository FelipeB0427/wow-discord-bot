import discord
from services.database import set_active_character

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

        self.select = discord.ui.Select(placeholder="Selecione seu personagem", options=options[:25])
        self.select.callback = self.select_callback
        self.add_item(self.select)
    
    async def select_callback(self, interaction: discord.Interaction):
        char_id = int(self.select.values[0])
        selected_char = next((c for c in self.characters if c['id'] == char_id), None)
        
        if selected_char:
            await set_active_character(str(interaction.user.id), selected_char['name'], selected_char['realm'])
            await interaction.response.send_message(f"✅ Personagem principal definido para: **{selected_char['name']}**", ephemeral=True)
        else:
            await interaction.response.send_message("❌ Houve um erro ao selecionar o personagem.", ephemeral=True)