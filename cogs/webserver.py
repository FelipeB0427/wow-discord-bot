import discord
from discord.ext import commands
from aiohttp import web
from services.database import save_characters
from services.blizzard import exchange_code_for_token, search_character_account

class WebServer(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.app = web.Application()
        self.app.add_routes([web.get('/callback', self.handle_callback)])

    async def cog_load(self):
        self.runner = web.AppRunner(self.app)
        await self.runner.setup()
        self.site = web.TCPSite(self.runner, '0.0.0.0', 8080)
        await self.site.start()
        print("Web server started on http://0.0.0.0:8080")
    
    async def cog_unload(self):
        await self.runner.cleanup()
        print("Web server stopped")
    
    async def handle_callback(self, request):
        code = request.query.get('code')
        discord_user_id = request.query.get('state')

        if not code or not discord_user_id:
            return web.Response(text="Missing code or discord_user_id", status=400)

        token = await exchange_code_for_token(self.bot.session, code)
        if not token:
            return web.Response(text="Failed to exchange code for token", status=500)
        
        wow_data = await search_character_account(self.bot.session, token)
        
        if wow_data and 'wow_accounts' in wow_data:
            char_list = []
            for account in wow_data['wow_accounts']:
                if 'characters' in account:
                    char_list.extend(account['characters'])

            await save_characters(discord_user_id, char_list)

            try:
                user = await self.bot.fetch_user(int(discord_user_id))
                chars = len(wow_data.get('wow_accounts', [{}])[0].get('characters', []))
                await user.send(f"✅ Autenticação concluída! Encontrei {chars} personagens na sua conta.")
            except Exception as e:
                print(f"Não foi possível enviar DM para o usuário {discord_user_id}: {e}")

        # 4. Envia uma mensagem direta (DM) no Discord confirmando o sucesso
        try:
            user = await self.bot.fetch_user(int(discord_user_id))
            chars = len(wow_data.get('wow_accounts', [{}])[0].get('characters', []))
            await user.send(f"✅ Autenticação concluída! Encontrei {chars} personagens na sua conta.")
        except Exception as e:
            print(f"Não foi possível enviar DM para o usuário {discord_user_id}: {e}")

        return web.Response(text="Autenticação concluída com sucesso! Você pode fechar esta aba e voltar para o Discord.")

async def setup(bot):
    await bot.add_cog(WebServer(bot))
        
