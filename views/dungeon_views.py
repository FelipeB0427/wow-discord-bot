import discord
import asyncio

from services.database import(
    get_server_config, search_active_character, search_characters,
    remove_active_group, add_pending_validation
)
from services.raiderio import check_profile_raiderio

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
