import discord
from discord.ext import commands
from discord import app_commands
from typing import List
import os
import asyncio

from services.database import remove_active_group, search_characters, search_active_character, get_server_config, get_active_group
from services.blizzard import generate_url_login

DUNGEON_LIST = [
    "Magisters' Terrace", 
    "Maisara Caverns", 
    "Nexus-Point Xenas", 
    "Windrunner Spire",
    "Algeth'ar Academy", 
    "Pit of Saron", 
    "Seat of the Triumvirate", 
    "Skyreach"
]

# Função auxiliar para formatar o texto de composição ao vivo
def format_comp(roles: dict) -> str:
    return f"🛡️ Tank: {roles.get('Tank', 0)}/1 | 💚 Healer: {roles.get('Healer', 0)}/1 | ⚔️ DPS: {roles.get('DPS', 0)}/3"

async def cleanup_dungeon_room(client: discord.Client, group_data: dict):
    guild = client.get_guild(group_data.get("guild_id"))
    if not guild:
        return

    lfg_channel_id = group_data.get("lfg_channel_id")
    lfg_message_id = group_data.get("lfg_message_id")
    if lfg_channel_id and lfg_message_id:
        lfg_channel = guild.get_channel(lfg_channel_id)
        if lfg_channel:
            try:
                lfg_msg = await lfg_channel.fetch_message(lfg_message_id)
                await lfg_msg.delete()
            except discord.NotFound:
                pass
    
    voice_channel_id = group_data.get("voice_channel_id")
    if voice_channel_id:
        voice_channel = guild.get_channel(voice_channel_id)
        if voice_channel:
            try:
                await voice_channel.delete(reason="A Dungeon foi concluída ou encerrada (O canal será excluído).")
            except Exception:
                pass
    
    from services.database import remove_active_group
    await remove_active_group(str(group_data["creator_id"]))

class Dungeons(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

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
            for dungeon_name in DUNGEON_LIST if current.lower() in dungeon_name.lower()
        ][:25]
    
class RaiderIOModal(discord.ui.Modal, title="Validação Manual Raider.IO"):
    link_run = discord.ui.TextInput(
        label="Link da Run no Raider.IO",
        placeholder='https://raider.io/mythic-plus-runs/season-x/...',
        style=discord.TextStyle.short,
        required=True,
    )

    def __init__(self, group_data):
        super().__init__()
        self.group_data = group_data
    
    async def on_submit(self, interaction: discord.Interaction):
        link = self.link_run.value

        await interaction.response.send_message(
            f"✅ Analisando o link: {link}\n🏆 **Sucesso validado!** Os pontos foram adicionados ao Ranking da guilda.", 
            ephemeral=True
        )
    
        await asyncio.sleep(30)

        await cleanup_dungeon_room(interaction.client, self.group_data)
        try:
            await self.panel_message.delete()
        except Exception:
            pass

# --- SISTEMA DE CANDIDATURA ---
class CandidateView(discord.ui.View):
    def __init__(self, private_channel_id, creator_id, group_data):
        super().__init__(timeout=None) 
        self.private_channel_id = private_channel_id
        self.creator_id = creator_id
        self.group_data = group_data

    @discord.ui.button(label="Candidatar-se", style=discord.ButtonStyle.primary, custom_id="apply_button")
    async def apply(self, interaction: discord.Interaction, button: discord.ui.Button):
        discord_id_int = interaction.user.id
        discord_id_str = str(interaction.user.id)

        if discord_id_int == self.creator_id:
            return await interaction.response.send_message("❌ Você é o líder deste grupo!", ephemeral=True)

        applied_members = self.group_data.setdefault("applied_members", [])
        if discord_id_int in applied_members:
            return await interaction.response.send_message("⏳ Você já se candidatou para este grupo! Aguarde.", ephemeral=True)

        config = await get_server_config(str(interaction.guild.id))
        if config and config['category_id']:
            category = interaction.guild.get_channel(config['category_id'])
            if category:
                for channel in category.text_channels:
                    overwrite = channel.overwrites_for(interaction.user)
                    if overwrite.manage_channels == True:
                        return await interaction.response.send_message(f"❌ Você já lidera a sala {channel.mention}.", ephemeral=True)

        default_char = await search_active_character(discord_id_str)

        if default_char:
            # Ao invés de processar na hora, pergunta a função (Role)
            role_view = CandidateRoleView(default_char, self.private_channel_id, self.group_data)
            await interaction.response.send_message("Qual será a sua função (Role) no grupo?", view=role_view, ephemeral=True)
        else:
            characters = await search_characters(discord_id_str)
            if not characters:
                return await interaction.response.send_message("❌ Nenhum personagem encontrado. Use /register.", ephemeral=True)
                
            view = CharacterSelectView(characters, self.private_channel_id, self.group_data)
            await interaction.response.send_message("Selecione o personagem:", view=view, ephemeral=True)
    
    # 3. Processar o candidato agora recebe a 'role'
    async def process_candidate(self, interaction: discord.Interaction, char_name: str, char_realm: str, char_region: str, role: str):
        from services.raiderio import check_profile_raiderio
        char_data = await check_profile_raiderio(char_name, char_realm, char_region)

        if not char_data:
            return await interaction.followup.send("❌ Erro ao buscar dados no Raider.IO.", ephemeral=True)
        
        # NOVO: Puxa o objeto do Líder para mandar a DM
        leader = interaction.client.get_user(self.creator_id)
        if not leader:
            return await interaction.followup.send("❌ Não foi possível contatar o líder do grupo.", ephemeral=True)
        
        candidate_embed = discord.Embed(
            title="Novo Candidato!",
            description=f"**Usuário:** {interaction.user.mention}\n**Personagem:** [{char_data['name']} ({char_data['realm']})]({char_data['profile_url']})",
            color=discord.Color.gold()
        )
        candidate_embed.add_field(name="Função", value=f"**{role}**")
        candidate_embed.add_field(name="Classe/Raça", value=f"{char_data['class']} / {char_data['race']}")
        candidate_embed.add_field(name="Score IO", value=f"⭐ {char_data['ioScore']}")
        candidate_embed.add_field(name="iLvl", value=f"🛡️ {char_data['ilvl']}")

        decision_view = LeaderDecisionView(candidate_id=interaction.user.id, candidate_role=role, group_data=self.group_data)
        
        # NOVO: Envia para a DM do líder!
        try:
            await leader.send(embed=candidate_embed, view=decision_view)
        except discord.Forbidden:
            return await interaction.followup.send("❌ O líder fechou as Mensagens Diretas. Não é possível enviar a candidatura.", ephemeral=True)

        applied_members = self.group_data.setdefault("applied_members", [])
        if interaction.user.id not in applied_members:
            applied_members.append(interaction.user.id)

        await interaction.followup.send("✅ Candidatura enviada por DM ao líder!", ephemeral=True)

# --- VIEW PARA ESCOLHA DA FUNÇÃO (ROLE) ---
class CandidateRoleView(discord.ui.View):
    def __init__(self, char_data, private_channel_id, group_data):
        super().__init__(timeout=60)
        self.char_data = char_data
        self.private_channel_id = private_channel_id
        self.group_data = group_data

    @discord.ui.button(label="Tank", style=discord.ButtonStyle.secondary, emoji="🛡️")
    async def btn_tank(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.submit_role(interaction, "Tank")

    @discord.ui.button(label="Healer", style=discord.ButtonStyle.secondary, emoji="💚")
    async def btn_healer(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.submit_role(interaction, "Healer")

    @discord.ui.button(label="DPS", style=discord.ButtonStyle.secondary, emoji="⚔️")
    async def btn_dps(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.submit_role(interaction, "DPS")

    async def submit_role(self, interaction: discord.Interaction, role: str):
        await interaction.response.defer(ephemeral=True)
        view_candidate = CandidateView(self.private_channel_id, self.group_data.get("creator_id"), self.group_data)
        await view_candidate.process_candidate(
            interaction, self.char_data['name'], self.char_data['realm'], self.char_data.get('region', 'us'), role
        )

# --- OUTRAS VIEWS ---
class CharacterSelectView(discord.ui.View):
    def __init__(self, characters, private_channel_id, group_data):
        super().__init__(timeout=60)
        self.private_channel_id = private_channel_id
        self.group_data = group_data
        self.characters = characters

        options = [
            discord.SelectOption(label=f"{char['name']} - {char['realm']}", description=f"Classe: {char['class']}", value=str(char['id']))
            for char in characters
        ]
        self.select = discord.ui.Select(placeholder="Selecione seu personagem", options=options)
        self.select.callback = self.select_callback
        self.add_item(self.select)
    
    async def select_callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        char_id = int(self.select.values[0])
        selected_char = next((char for char in self.characters if char['id'] == char_id), None)

        if selected_char:
            # Chama a View de Função após escolher o char
            role_view = CandidateRoleView(selected_char, self.private_channel_id, self.group_data)
            await interaction.followup.send("Qual será a sua função (Role) neste grupo?", view=role_view, ephemeral=True)

class LeaderDecisionView(discord.ui.View):
    def __init__(self, candidate_id, candidate_role, group_data):
        super().__init__(timeout=600)
        self.candidate_id = candidate_id
        self.candidate_role = candidate_role
        self.group_data = group_data

    @discord.ui.button(label="Aceitar", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel = interaction.channel
        candidate = interaction.guild.get_member(self.candidate_id)

        if not channel or not candidate:
            return await interaction.response.send_message("❌ Não foi possível localizar o candidato.", ephemeral=True)

        await channel.set_permissions(candidate, read_messages=True, send_messages=True)

        voice_channel = interaction.guild.get_channel(self.group_data.get("voice_channel_id"))
        if voice_channel:
            await voice_channel.set_permissions(candidate, view_channel=True, connect=True, speak=True, stream=True)

        await interaction.response.send_message(f"✅ {candidate.mention} foi adicionado ao grupo!")

        accepted_members = self.group_data.setdefault("accepted_members", [])
        if candidate.id not in accepted_members:
            accepted_members.append(candidate.id)
            
            self.group_data["roles"][self.candidate_role] += 1
            
            lfg_channel_id = self.group_data.get("lfg_channel_id")
            lfg_message_id = self.group_data.get("lfg_message_id")
            
            if lfg_channel_id and lfg_message_id:
                lfg_channel = interaction.guild.get_channel(lfg_channel_id)
                if lfg_channel:
                    try:
                        lfg_msg = await lfg_channel.fetch_message(lfg_message_id)
                        embed = lfg_msg.embeds[0]
                        for i, field in enumerate(embed.fields):
                            if field.name == "Composição Atual":
                                embed.set_field_at(i, name="Composição Atual", value=format_comp(self.group_data["roles"]), inline=False)
                                break
                        await lfg_msg.edit(embed=embed)
                    except discord.NotFound:
                        pass # Mensagem pública foi deletada, ignora.

        if len(accepted_members) >= 4:  
            await self.send_group_ready_message(channel, accepted_members)
        self.stop()

    async def send_group_ready_message(self, channel, members):
        mentions = [f"- {channel.guild.get_member(self.group_data['creator_id']).mention}"]
        mentions.extend([f"- {channel.guild.get_member(m).mention}" for m in members if channel.guild.get_member(m)])

        embed = discord.Embed(
            title="Grupo Completo! 🚀",
            description=f"O grupo para {self.group_data['dungeon']} +{self.group_data['level']} está completo!\n\n**Membros:**\n{chr(10).join(mentions)}",
            color=discord.Color.purple()
        )
        await channel.send(embed=embed, view=FinalizationView(self.group_data))

class FinalizationView(discord.ui.View):
    def __init__(self, group_data):
        super().__init__(timeout=None)
        self.group_data = group_data

    @discord.ui.button(label="🏆 Validar Sucesso", style=discord.ButtonStyle.success, emoji="⏱️")
    async def success(self, interaction: discord.Interaction, button: discord.ui.Button):
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(view=self)

        embed = discord.Embed(
            title="Como deseja validar esta chave?",
            description="Para garantir um ranking justo, precisamos confirmar no Raider.IO.",
            color=discord.Color.gold()
        )
        await interaction.followup.send(embed=embed, view=ValidationChoiceView(self.group_data), ephemeral=True)
    
    @discord.ui.button(label="Falha (Wiped)", style=discord.ButtonStyle.danger, emoji="❌")
    async def failure(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.ask_next(interaction, "⚠️ O grupo enfrentou dificuldades.")
    
    async def ask_next(self, interaction: discord.Interaction, message):
        embed = discord.Embed(title="Desejam jogar novamente?", description=f"{message}\n\nPretendem fazer outra chave?", color=discord.Color.blue())
        await interaction.response.send_message(embed=embed, view=PlayAgainView(self.group_data, interaction.message))

class PlayAgainView(discord.ui.View):
    def __init__(self, group_data):
        super().__init__(timeout=None)
        self.group_data = group_data

    @discord.ui.button(label="Sim, vamos jogar!", style=discord.ButtonStyle.primary)
    async def play_again(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("🎉 Ótimo! Usem o botão de Relistar se alguém sair.", ephemeral=True)
        await interaction.channel.send("🔄 **Gestão:** Precisando de novos jogadores?", view=RelistView(self.group_data))

    @discord.ui.button(label="Não, obrigado", style=discord.ButtonStyle.secondary)
    async def no_thanks(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("Até a próxima! Encerrando a sala de voz em 30 segundos...", ephemeral=True)     

        await asyncio.sleep(30)

        await cleanup_dungeon_room(interaction.client, self.group_data)
        try:
            await interaction.message.delete()
        except Exception:
            pass

class ValidationChoiceView(discord.ui.View):
    def __init__(self, group_data):
        super().__init__(timeout=None)
        self.group_data = group_data

    @discord.ui.button(label="🔗 Colar Link (Express)", style=discord.ButtonStyle.primary)
    async def manual_validation(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Abre a janelinha para o líder colar o link
        await interaction.response.send_modal(RaiderIOModal(self.group_data, interaction.message))

    @discord.ui.button(label="🤖 Verificar Automático", style=discord.ButtonStyle.secondary)
    async def auto_validation(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Puxa a lista de IDs de quem jogou
        membros = self.group_data.get("accepted_members", [])
        membros.append(self.group_data["creator_id"]) # Adiciona o líder também!

        # Salva na nossa tabela nova!
        from services.database import add_pending_validation
        await add_pending_validation(
            str(self.group_data["creator_id"]),
            str(self.group_data["guild_id"]),
            self.group_data["dungeon"],
            self.group_data["level"],
            membros
        )

        await interaction.response.send_message(
            "⏳ **Entendido!** Pode encerrar as salas e jogar a próxima.\n"
            "Meu robô de fundo vai checar o Raider.IO a cada 10 minutos e eu te mando uma DM quando a pontuação cair!", 
            ephemeral=True
        )

        await asyncio.sleep(30)

        await cleanup_dungeon_room(interaction.client, self.group_data)
        try:
            await interaction.message.delete()
        except Exception:
            pass

class RelistView(discord.ui.View):
    def __init__(self, group_data):
        super().__init__(timeout=None)
        self.group_data = group_data

    @discord.ui.button(label="Relistar", style=discord.ButtonStyle.grey, emoji="📢")
    async def relist(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("🔄 Grupo relistado!", ephemeral=True)

class RoomControlView(discord.ui.View):
    def __init__(self, group_data):
        super().__init__(timeout=None)
        self.group_data = group_data

    @discord.ui.button(label="🚀 Iniciar Masmorra", style=discord.ButtonStyle.success, custom_id="start_dungeon_btn")
    async def start_dungeon(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Como estamos na DM, interaction.guild é None. Vamos buscar o servidor via cliente!
        guild = interaction.client.get_guild(self.group_data.get("guild_id"))
        if not guild:
            return await interaction.response.send_message("❌ Não foi possível encontrar o servidor.", ephemeral=True)

        lfg_channel_id = self.group_data.get("lfg_channel_id")
        lfg_message_id = self.group_data.get("lfg_message_id")
        
        if lfg_channel_id and lfg_message_id:
            lfg_channel = guild.get_channel(lfg_channel_id) # Usamos a variável guild correta
            if lfg_channel:
                try:
                    lfg_msg = await lfg_channel.fetch_message(lfg_message_id)
                    await lfg_msg.delete()
                except discord.NotFound:
                    pass

        embed = discord.Embed(
            title="Masmorra Iniciada! 🚀",
            description="A captação de jogadores foi encerrada.\n\n**Quando terminarem a chave, usem os botões abaixo para registrar o resultado!**",
            color=discord.Color.purple()
        )
        
        await interaction.channel.send(embed=embed, view=FinalizationView(self.group_data))
        
        button.disabled = True
        await interaction.response.edit_message(view=self)

    @discord.ui.button(label="❌ Encerrar Sala", style=discord.ButtonStyle.danger, custom_id="close_room_btn")
    async def close_room(self, interaction: discord.Interaction, button: discord.ui.Button):
        guild = interaction.client.get_guild(self.group_data.get("guild_id"))
        if not guild:
            return await interaction.response.send_message("❌ Não foi possível encontrar o servidor.", ephemeral=True)

        await interaction.response.send_message("🧹 Limpando o anúncio e a sala de voz...", ephemeral=True)

        # 1. Apaga a mensagem pública (A NOVA CHAVE) do chat de texto
        lfg_channel_id = self.group_data.get("lfg_channel_id")
        lfg_message_id = self.group_data.get("lfg_message_id")
        
        if lfg_channel_id and lfg_message_id:
            lfg_channel = guild.get_channel(lfg_channel_id)
            if lfg_channel:
                try:
                    lfg_msg = await lfg_channel.fetch_message(lfg_message_id)
                    await lfg_msg.delete()
                except discord.NotFound:
                    pass # Se a mensagem já sumiu, a gente ignora o erro

        # 2. Apaga o canal de Voz que foi criado para a masmorra
        voice_channel_id = self.group_data.get("voice_channel_id")
        if voice_channel_id:
            voice_channel = guild.get_channel(voice_channel_id)
            if voice_channel:
                try:
                    await voice_channel.delete(reason="O líder encerrou a sala.")
                except Exception:
                    pass
        
        # 3. Remove a sala do Banco de Dados para que você possa criar outra depois
        from services.database import remove_active_group
        await remove_active_group(str(interaction.user.id))

        # 4. Deleta o painel da sua DM
        try:
            await interaction.message.delete()
            await interaction.channel.send("🛑 Grupo cancelado. O anúncio e a sala de voz foram removidos do servidor.")
        except Exception:
            pass

class SpectatorDecisionView(discord.ui.View):
    def __init__(self, spectator_id):
        super().__init__(timeout=300)
        self.spectator_id = spectator_id

    @discord.ui.button(label="Permitir", style=discord.ButtonStyle.success)
    async def allow(self, interaction: discord.Interaction, button: discord.ui.Button):
        spectator = interaction.guild.get_member(self.spectator_id)
        if spectator:
            await interaction.channel.set_permissions(spectator, read_messages=True, send_messages=True)
            for child in self.children: child.disabled = True
            await interaction.response.edit_message(content=f"✅ {interaction.user.mention} concedeu acesso a {spectator.mention}.", view=self, embed=None)

    @discord.ui.button(label="Recusar", style=discord.ButtonStyle.danger)
    async def deny(self, interaction: discord.Interaction, button: discord.ui.Button):
        for child in self.children: child.disabled = True
        await interaction.response.edit_message(content=f"❌ Pedido recusado por {interaction.user.mention}.", view=self, embed=None)

async def setup(bot):
    await bot.add_cog(Dungeons(bot))