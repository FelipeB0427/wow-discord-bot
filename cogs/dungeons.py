import discord
from discord.ext import commands
from discord import app_commands

from typing import List

import os
import asyncio
import json

from services.database import remove_active_group, search_characters, search_active_character, get_server_config, get_active_group
from services.blizzard import generate_url_login

from views.dungeon_views import format_comp, RoomControlView, CandidateView

def load_dungeons_from_json():
    try:
        with open('data/dungeons.json', encoding='utf-8') as f:
            data = json.load(f)
        return data.get("dungeons", [])
    except FileNotFoundError:
        return []

# Função auxiliar para formatar o texto de composição ao vivo
def format_comp(roles: dict) -> str:
    return f"🛡️ Tank: {roles.get('Tank', 0)}/1 | 💚 Healer: {roles.get('Healer', 0)}/1 | ⚔️ DPS: {roles.get('DPS', 0)}/3"

class Dungeons(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.dungeon_list = load_dungeons_from_json()

    @app_commands.command(name="configurar_bot", description="[Admin] Configura os canais e categorias do bot")
    @app_commands.checks.has_permissions(administrator=True)
    async def configurar_bot(
        self, 
        interaction: discord.Interaction, 
        lfg_channel: discord.TextChannel, 
        dungeon_category: discord.CategoryChannel
    ):
        from services.database import save_server_config
        await save_server_config(str(interaction.guild_id), lfg_channel.id, dungeon_category.id)
        
        embed = discord.Embed(
            title="⚙️ Setup Concluído",
            description="O bot foi configurado com sucesso para este servidor!",
            color=discord.Color.brand_green()
        )
        embed.add_field(name="Canal de Anúncios", value=lfg_channel.mention, inline=False)
        embed.add_field(name="Categoria das Salas", value=dungeon_category.name, inline=False)
        
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="register", description="Registre sua conta Blizzard para participar dos grupos de Mythic Plus")
    async def register(self, interaction: discord.Interaction):
        url_login = generate_url_login(str(interaction.user.id))
        
        embed = discord.Embed(
            title="🔗 Registro de Conta Blizzard",
            description=f"Para registrar sua conta Blizzard e participar dos grupos de Mythic Plus, clique no link abaixo:\n\n🔗 {url_login}",
            color=discord.Color.blue()
        )
        
        view = discord.ui.View()
        view.add_item(discord.ui.Button(label="Fazer login na Blizzard", style=discord.ButtonStyle.link, url=url_login))
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="mplus", description="Inicia a montagem de um grupo")
    @app_commands.choices(funcao_lider=[
        app_commands.Choice(name="🛡️ Tank", value="Tank"),
        app_commands.Choice(name="💚 Healer", value="Healer"),
        app_commands.Choice(name="⚔️ DPS", value="DPS")
    ])
    async def mplus(
        self, 
        interaction: discord.Interaction, 
        dungeon: str, 
        level: int, 
        funcao_lider: app_commands.Choice[str],
        min_io: int = 0, 
        min_ilvl: int = 0
    ):
        guild = interaction.guild
        author = interaction.user

        from services.database import get_server_config
        config = await get_server_config(str(guild.id))
        if not config:
            return await interaction.response.send_message("❌ Um administrador precisa executar o comando `/configurar_bot` primeiro.", ephemeral=True)

        lfg_channel = guild.get_channel(config['lfg_channel_id'])
        category = guild.get_channel(config['category_id'])

        # 1. CRIA A SALA DE VOZ
        voice_overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=True, connect=False),
            author: discord.PermissionOverwrite(view_channel=True, connect=True, speak=True, stream=True, manage_channels=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, connect=True, manage_channels=True)
        }
        voice_name = f"🔊 {dungeon} +{level}"
        voice_channel = await guild.create_voice_channel(name=voice_name, category=category, overwrites=voice_overwrites)

        # 2. CONFIGURA OS DADOS DO GRUPO (AGORA COM O ID DA VOZ)
        group_data = {
            "dungeon": dungeon,
            "level": level,
            "creator_id": author.id,
            "roles": {"Tank": 0, "Healer": 0, "DPS": 0},
            "lfg_channel_id": lfg_channel.id,
            "voice_channel_id": voice_channel.id,
            "guild_id": guild.id 
        }
        group_data["roles"][funcao_lider.value] += 1

        # 3. ENVIA O PAINEL PARA A DM DO LÍDER
        welcome_embed = discord.Embed(
            title="🏰 Painel de Controle do Grupo",
            description=f"Seu anúncio para **{dungeon} +{level}** está ativo no servidor!\nA sala de voz **{voice_name}** foi criada.\n\nAs fichas dos candidatos aparecerão aqui abaixo.",
            color=discord.Color.dark_grey()
        )
        control_view = RoomControlView(group_data=group_data)

        try:
            await author.send(embed=welcome_embed, view=control_view)
        except discord.Forbidden:
            # Se a DM falhar, deletamos o canal de voz criado para não sujar o servidor
            await voice_channel.delete()
            return await interaction.response.send_message(
                "❌ **Suas Mensagens Diretas estão desativadas!**\nPermita mensagens diretas de membros para usar este comando.", 
                ephemeral=True
            )

        await interaction.response.send_message(
            "✅ Grupo criado! Verifique suas Mensagens Diretas (DMs) com o bot.", 
            ephemeral=True, 
            delete_after=10.0 
        )

        # 4. PUBLICA O ANÚNCIO (NOVA CHAVE) NO CHAT DE TEXTO
        lfg_embed = discord.Embed(
            title=f"⚔️ NOVA CHAVE: {dungeon} +{level}",
            description=f"Líder: {author.mention}\nRequisitos: ⭐ {min_io}+ IO | 🛡️ {min_ilvl}+ iLvl",
            color=discord.Color.green()
        )
        lfg_embed.add_field(name="Composição Atual", value=format_comp(group_data["roles"]), inline=False)

        view = CandidateView(private_channel_id=None, creator_id=author.id, group_data=group_data)
        msg = await lfg_channel.send(embed=lfg_embed, view=view)
        view.group_data["lfg_message_id"] = msg.id
        
        # 5. SALVA NO BANCO (CORREÇÃO DO ERRO TYPEERROR)
        # Passamos 0 no lugar do canal de texto, pois não usamos mais ele.
        from services.database import register_active_group
        await register_active_group(
            creator_id=str(author.id),
            channel_id=0, 
            voice_channel_id=voice_channel.id,
            message_id=msg.id,
            guild_id=str(guild.id)
        )
    
    @app_commands.command(name="cancel-mplus", description="Encerra o grupo e deleta a sala (apenas para líderes)")
    async def cancel_mplus(self, interaction: discord.Interaction):

        author_id = str(interaction.user.id)
        group = await get_active_group(author_id)

        if not group:
            return await interaction.response.send_message("❌ Você não tem um grupo ativo para cancelar.", ephemeral=True)
        
        await interaction.response.defer(ephemeral=True)

        config = await get_server_config(str(interaction.guild.id))
        if config:
            lfg_channel = interaction.guild.get_channel(config['lfg_channel_id'])
            if lfg_channel:
                try:
                    lfg_msg = await lfg_channel.fetch_message(group['message_id'])
                    await lfg_msg.delete()
                except discord.NotFound:
                    pass # A mensagem já foi apagada manualmente, podemos seguir em frente
        
        dungeon_channel = interaction.guild.get_channel(group['channel_id'])
        if dungeon_channel:
            try:
                await dungeon_channel.delete(reason="Grupo cancelado pelo líder.")
            except discord.NotFound:
                pass # A sala já foi apagada manualmente, podemos seguir em frente
        
        await remove_active_group(author_id)

        await interaction.followup.send("✅ Seu grupo foi cancelado e a sala foi deletada.", ephemeral=True)

    @mplus.autocomplete('dungeon')
    async def dungeon_autocomplete(self, interaction: discord.Interaction, current: str) -> List[app_commands.Choice[str]]:
        return [
            app_commands.Choice(name=dungeon_name, value=dungeon_name)
            for dungeon_name in self.dungeon_list if current.lower() in dungeon_name.lower()
        ][:25]

async def setup(bot):
    await bot.add_cog(Dungeons(bot))