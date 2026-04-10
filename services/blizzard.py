import aiohttp
import os
import base64
import urllib.parse

# .env load
CLIENT_ID = os.getenv('BLIZZARD_CLIENT_ID')
CLIENT_SECRET = os.getenv('BLIZZARD_CLIENT_SECRET')
REDIRECT_URI = os.getenv('BLIZZARD_REDIRECT_URI')

def generate_url_login(discord_user_id: str) -> str:
    base_url = f"https://oauth.battle.net/authorize"

    params = {
        "client_id": CLIENT_ID,
        "scope": "wow.profile",
        "state": discord_user_id,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code"
    }

    secure_url = f"{base_url}?{urllib.parse.urlencode(params)}"

    return secure_url

async def exchange_code_for_token(code: str) -> str | None:
    url = "https://oauth.battle.net/token"

    credentuals = f"{CLIENT_ID}:{CLIENT_SECRET}"
    encoded_credentials = base64.b64encode(credentuals.encode()).decode()

    headers = {
        "Authorization": f"Basic {encoded_credentials}",
        "Content-Type": "application/x-www-form-urlencoded"
    }

    data = {
        "redirect_uri": REDIRECT_URI,
        "scope": "wow.profile",
        "grant_type": "authorization_code",
        "code": code
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(url, headers=headers, data=data) as response:
            if response.status == 200:
                token_data = await response.json()
                return token_data.get("access_token")
            else:
                return None

async def search_character_account(token: str) -> dict | None:
    url = "https://us.api.blizzard.com/profile/user/wow?namespace=profile-us&locale=en_US"

    headers = {
        "Authorization": f"Bearer {token}"
    }

    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers) as response:
            if response.status == 200:
                return await response.json()
            else:
                return None