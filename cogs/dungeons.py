import discord
from discord.ext import commands
from discord import app_commands
from typing import List
import os

# Lista de masmorras disponíveis na Season 1 de Midnight para Mythic Plus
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

# IDs de configuração (Idealmente viriam do .env ou Banco de Dados)
ID_CANAL_ANUNCIOS = 123456789012345678  # Substitua pelo ID do seu canal de LFG

class Masmorras(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="mplus", description="Inicia a montagem de um grupo")
    async def mplus(
        self, 
        interaction: discord.Interaction, 
        dungeon: str, 
        level: int, 
        min_io: int = 0, 
        min_ilvl: int = 0
        ):
        guild = interaction.guild
        autor = interaction.user

        # 1. CRIAR A SALA PRIVADA (CANAL DE TEXTO)
        # Definimos permissões: Ver para o autor e o bot, negar para o resto (@everyone)
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            autor: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_channels=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True)
        }
        
        nome_canal = f"grupo-{dungeon}-{level}-{autor.name}"
        canal_privado = await guild.create_text_channel(name=nome_canal, overwrites=overwrites)

        await interaction.response.send_message(f"✅ Sala criada: {canal_privado.mention}", ephemeral=True)

        # 2. ENVIAR ANÚNCIO NO CANAL PÚBLICO
        canal_lfg = guild.get_channel(ID_CANAL_ANUNCIOS)
        
        embed_lfg = discord.Embed(
            title=f"⚔️ NOVA CHAVE: {dungeon} +{level}",
            description=f"Líder: {autor.mention}\nRequisitos: ⭐ {min_io}+ IO | 🛡️ {min_ilvl}+ iLvl",
            color=discord.Color.green()
        )
        
        # Passamos o ID do canal privado para a View para que o botão saiba para onde enviar os candidatos
        view = CandidaturaView(
            canal_privado_id=canal_privado.id,
            criador_id=autor.id,
            group_data={
                "dungeon": dungeon,
                "level": level,
                "creator_id": autor.id,
            }
        )
        await canal_lfg.send(embed=embed_lfg, view=view)

        # 3. MENSAGEM INICIAL NA SALA PRIVADA
        await canal_privado.send(f"🏰 **Sala de Comando do Grupo**\n{autor.mention}, os candidatos aparecerão aqui abaixo.")

# --- SISTEMA DE CANDIDATURA (BOTÕES) ---

class CandidaturaView(discord.ui.View):
    def __init__(self, canal_privado_id, criador_id, group_data):
        super().__init__(timeout=None) # Sem timeout para o anúncio não expirar
        self.canal_privado_id = canal_privado_id
        self.criador_id = criador_id
        self.group_data = group_data

    @discord.ui.button(label="Candidatar-se", style=discord.ButtonStyle.primary, custom_id="apply_button")
    async def aplicar(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Aqui você chamaria a função que busca dados no Raider.IO
        # Por enquanto, usaremos dados fictícios para exemplificar
        dados_fake = {
            "classe": "Paladin",
            "raca": "Blood Elf",
            "io": 1672,
            "ilvl": 250
        }

        canal_privado = interaction.guild.get_channel(self.canal_privado_id)
        
        if not canal_privado:
            return await interaction.response.send_message("Este grupo não existe mais.", ephemeral=True)

        # Notifica o líder na sala privada
        embed_candidate = discord.Embed(
            title="Novo Candidato!",
            description=f"**Usuário:** {interaction.user.mention}\n**Personagem:** NomeDoChar (Azralon)",
            color=discord.Color.gold()
        )
        embed_candidate.add_field(name="Classe/Raça", value=f"{dados_fake['classe']} / {dados_fake['raca']}")
        embed_candidate.add_field(name="Score IO", value=f"⭐ {dados_fake['io']}")
        embed_candidate.add_field(name="iLvl", value=f"🛡️ {dados_fake['ilvl']}")

        # Botões de Decisão para o Líder
        view_decisao = LeaderDecisionView(candidate_id=interaction.user.id, group_data=self.group_data)
        
        await canal_privado.send(embed=embed_candidate, view=view_decisao)
        await interaction.response.send_message("Sua candidatura foi enviada ao líder!", ephemeral=True)

class LeaderDecisionView(discord.ui.View):
    def __init__(self, candidate_id, group_data):
        super().__init__(timeout=600)
        self.candidate_id = candidate_id
        self.group_data = group_data

    @discord.ui.button(label="Aceitar", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel = interaction.channel
        candidate = interaction.guild.get_member(self.candidate_id)

        if channel is None or candidate is None:
            return await interaction.response.send_message("Não foi possível localizar o candidato ou o canal.", ephemeral=True)

        # Adiciona o candidato ao canal privado
        await channel.set_permissions(candidate, read_messages=True, send_messages=True)
        await interaction.response.send_message(f"✅ {candidate.mention} foi adicionado ao grupo!")

        accepted_members = self.group_data.setdefault("accepted_members", [])
        if candidate.id not in accepted_members:
            accepted_members.append(candidate.id)

        if len(accepted_members) >= 4:  # Considerando o líder + 4 candidatos
            await self.send_group_ready_message(channel, accepted_members)

        self.stop()

    async def send_group_ready_message(self, channel, members):
        mentions = []

        leader = channel.guild.get_member(self.group_data["creator_id"])
        if leader is not None:
            mentions.append(f"- {leader.mention}")

        for member_id in members:
            member = channel.guild.get_member(member_id)
            if member is not None:
                mentions.append(f"- {member.mention}")

        names_list = "\n".join(mentions)

        embed = discord.Embed(
            title="Grupo Completo! 🚀",
            description=f"O grupo para {self.group_data['dungeon']} +{self.group_data['level']} está completo!\n\n**Membros:**\n{names_list}",
            color=discord.Color.purple()
        )

        view = FinalizationView(self.group_data)
        await channel.send(embed=embed, view=view)

# --- VIEW DE FINALIZAÇÃO (OPÇÕES PARA O LÍDER) ---
class FinalizationView(discord.ui.View):
    def __init__(self, group_data):
        super().__init__(timeout=None)
        self.group_data = group_data

    @discord.ui.button(label="Sucesso (Timed)", style=discord.ButtonStyle.success, emoji="⏱️")
    async def success(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.ask_next(interaction, "✅ Parabéns! O grupo teve sucesso e completou a chave dentro do tempo!")
    
    @discord.ui.button(label="Falha (Wiped)", style=discord.ButtonStyle.danger, emoji="❌")
    async def failure(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.ask_next(interaction, "⚠️ O grupo enfrentou dificuldades e não conseguiu completar a chave.")
    
    async def ask_next(self, interaction: discord.Interaction, message):
        embed = discord.Embed(
            title="Desejam jogar novamente?",
            description=f"{message}\n\nVocês pretendem realizar outra masmorra juntos?",
            color=discord.Color.blue()
        )

        view = PlayAgainView(self.group_data)
        await interaction.response.send_message(embed=embed, view=view)

# --- VIEW DE REJOGAR ---
class PlayAgainView(discord.ui.View):
    def __init__(self, group_data):
        super().__init__(timeout=None)
        self.group_data = group_data

    @discord.ui.button(label="Sim, vamos jogar!", style=discord.ButtonStyle.primary)
    async def play_again(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("🎉 Ótimo! Se alguém sair, use o botão 'Relistar' para adicionar um novo membro.", ephemeral=True)

        view_relist = RelistView(self.group_data)
        await interaction.channel.send("🔄 **Gestão de Grupo:** Se precisar de novos jogadores, clique abaixo:", view=view_relist)

    @discord.ui.button(label="Não, obrigado", style=discord.ButtonStyle.secondary)
    async def no_thanks(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message("Entendido! Esperamos que tenham se divertido. Até a próxima!", ephemeral=True)
        import asyncio
        await asyncio.sleep(20)  # Dá um tempo para o líder ler a mensagem antes
        await interaction.channel.delete()  # Deleta a sala privada após a decisão do líder

# --- RELIST VIEW ---
class RelistView(discord.ui.View):
    def __init__(self, group_data):
        super().__init__(timeout=None)
        self.group_data = group_data

    @discord.ui.button(label="Relistar para Novos Membros", style=discord.ButtonStyle.grey, emoji="📢")
    async def relist(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Lógica para relistar o grupo no canal de anúncios
        await interaction.response.send_message("🔄 O grupo foi relistado! Novos candidatos podem se inscrever agora.", ephemeral=True)
        # Aqui você pode reutilizar a lógica de anúncio do comando /mplus para criar um novo anúncio com os mesmos dados da masmorra