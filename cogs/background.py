import discord
from discord.ext import commands, tasks

from services.raiderio import check_profile_raiderio, check_recent_runs
from services.database import DB_NAME, search_active_character
import aiosqlite

class BackgroundTasks(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.check_pending_runs.start()

    def cog_unload(self):
        self.check_pending_runs.cancel()
    
    @tasks.loop(minutes=10.0)
    async def check_pending_runs(self):
        async with aiosqlite.connect(DB_NAME) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute('SELECT * FROM pending_validations') as cursor:
                pending_runs = await cursor.fetchall()

        if not pending_runs:
            return
        
        print(f"🔍 [Auto-Validação] Verificando {len(pending_runs)} grupos pendentes...")

        for run in pending_runs:
            run_id = run['id']
            creator_id = run['creator_id']
            dungeon_name = run['dungeon_name']
            dungeon_level = run['dungeon_level']

            leader = await search_active_character(creator_id)
            if not leader:
                print(f"⚠️ [Auto-Validação] Líder {creator_id} não tem personagem ativo. Pulando validação do grupo {run_id}.")
                continue

            recent_runs = await check_recent_runs(self.bot.session, leader['name'], leader['realm'])
            if not recent_runs:
                print(f"⚠️ [Auto-Validação] Não foi possível obter runs recentes para {leader['name']}. Pulando validação do grupo {run_id}.")
                continue

            success = False

            for api_run in recent_runs:
                if api_run.get('dungeon', '').lower() == dungeon_name.lower() or api_run.get('short_name', '').lower() == dungeon_name.lower():      
                   if api_run.get('mythic_level', 0) >= dungeon_level and api_run.get('num_keystone_upgrades', 0) > 0:
                        success = True
                        url_da_run = api_run.get('url', 'https://raider.io')
                        break

            if success:
                leader = self.bot.get_user(int(creator_id))
                if leader:
                    try:
                        embed = discord.Embed(
                            title="🏆 Sucesso Validado Automaticamente!",
                            description=f"Sua chave de **{dungeon_name} +{dungeon_level}** apareceu no Raider.IO e foi concluída no tempo!\n\nOs pontos de todo o seu grupo foram creditados.",
                            color=discord.Color.green(),
                            url=url_da_run
                        )
                        await leader.send(embed=embed)
                    except Exception as e:
                        print(f"⚠️ [Auto-Validação] Não foi possível enviar DM para o líder {creator_id}: {e}")
                        pass

                async with aiosqlite.connect(DB_NAME) as db:
                    await db.execute('DELETE FROM pending_validations WHERE id = ?', (run_id,))
                    await db.commit()

    @check_pending_runs.before_loop
    async def before_check_pending_runs(self):
        await self.bot.wait_until_ready()
    
async def setup(bot):
    await bot.add_cog(BackgroundTasks(bot))