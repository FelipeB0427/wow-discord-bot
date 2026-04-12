import aiohttp

async def check_profile_raiderio(char_name: str, realm: str, region: str):
    # DICA: Na API do RaiderIO, os campos extras são separados por vírgula, não por ponto!
    base_url = "https://raider.io/api/v1/characters/profile?region={region}&realm={realm}&name={char_name}&fields=mythic_plus_scores_by_season:current,gear"

    async with aiohttp.ClientSession() as session:
        async with session.get(base_url.format(region=region, realm=realm, char_name=char_name)) as response:
            if response.status == 200:
                data = await response.json()
            else:
                return None
            
            try:
                # O Raider.IO costuma retornar uma lista nesse campo
                ioScore = data['mythic_plus_scores_by_season'][0]['scores']['all']
            except (KeyError, IndexError, TypeError):
                ioScore = 0.0

            char_ilvl = data.get('gear', {}).get('item_level_equipped', 0)
            char_class = data.get('class', '---')
            char_race = data.get('race', '---')

            return {
                "name": data.get('name'),
                "realm": data.get('realm'),
                "class": char_class,
                "race": char_race,
                "ilvl": char_ilvl,
                "ioScore": ioScore,
                "profile_url": data.get('profile_url') # Ajustado para bater com o dungeons.py
            }

async def check_recent_runs(char_name: str, realm: str, region: str = "us"):
    base_url = "https://raider.io/api/v1/characters/profile?region={region}&realm={realm}&name={char_name}&fields=mythic_plus_recent_runs"

    async with aiohttp.ClientSession() as session:
        async with session.get(base_url.format(region=region, realm=realm, char_name=char_name)) as response:
            if response.status == 200:
                data = await response.json()
                return data.get('mythic_plus_recent_runs', [])
            else:
                return None