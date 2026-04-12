import aiosqlite

DB_NAME = "hopweibot.db"

async def start_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute('PRAGMA journal_mode=WAL;')
        
        await db.execute('''
            CREATE TABLE IF NOT EXISTS characters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                discord_id TEXT NOT NULL,
                name TEXT NOT NULL,
                realm TEXT NOT NULL,
                region TEXT NOT NULL,
                class TEXT,
                level INTEGER,
                is_active BOOLEAN DEFAULT 0
            )
        ''')
        await db.commit()

        await db.execute('''
            CREATE TABLE IF NOT EXISTS server_configs (
                guild_id TEXT PRIMARY KEY,
                lfg_channel_id INTEGER,
                category_id INTEGER
            )
        ''')
        await db.commit()

        await db.execute('''
            CREATE TABLE IF NOT EXISTS active_groups (
                creator_id TEXT PRIMARY KEY,
                channel_id INTEGER,
                voice_channel_id INTEGER,
                message_id INTEGER,
                guild_id TEXT
            )
        ''')
        await db.commit()

        await db.execute('''
            CREATE TABLE IF NOT EXISTS pending_validations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                creator_id TEXT,
                guild_id TEXT,
                dungeon_name TEXT,
                dungeon_level INTEGER,
                members TEXT
            )
        ''')
        await db.commit()

async def register_active_group(creator_id: str, channel_id: int, voice_channel_id: int, message_id: int, guild_id: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute('''
            INSERT INTO active_groups (creator_id, channel_id, voice_channel_id, message_id, guild_id)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(creator_id) DO UPDATE SET
                channel_id=excluded.channel_id,
                voice_channel_id=excluded.voice_channel_id,
                message_id=excluded.message_id
        ''', (creator_id, channel_id, voice_channel_id, message_id, guild_id))
        await db.commit()

async def get_active_group(creator_id: str):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute('SELECT * FROM active_groups WHERE creator_id = ?', (creator_id,)) as cursor:
            return await cursor.fetchone()

async def remove_active_group(creator_id: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute('DELETE FROM active_groups WHERE creator_id = ?', (creator_id,))
        await db.commit()

async def save_server_config(guild_id: str, lfg_channel_id: int, category_id: int):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute('''
            INSERT INTO server_configs (guild_id, lfg_channel_id, category_id)
            VALUES (?, ?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET
                lfg_channel_id = excluded.lfg_channel_id,
                category_id = excluded.category_id
        ''', (guild_id, lfg_channel_id, category_id))
        await db.commit()

async def get_server_config(guild_id: str):
    async with aiosqlite.connect(DB_NAME) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute('SELECT lfg_channel_id, category_id FROM server_configs WHERE guild_id = ?', (guild_id,)) as cursor:
            return await cursor.fetchone()

async def save_characters(discord_id: str, character_list: list, region: str = "us"):
    """Apaga os personagens antigos do usuário e salva a lista atualizada."""
    async with aiosqlite.connect(DB_NAME) as db:
        # Limpa os dados antigos desse usuário para evitar duplicatas
        await db.execute('DELETE FROM characters WHERE discord_id = ?', (discord_id,))
        
        # Insere os novos
        for char in character_list:
            # Pegamos apenas personagens no nível máximo
            if char.get('level', 0) >= 90:
                # CORREÇÃO AQUI: Acessamos os dados diretamente da raiz do objeto 'char'
                char_name = char.get('name', 'Desconhecido')
                realm = char.get('realm', {}).get('slug', 'desconhecido')
                char_class = char.get('playable_class', {}).get('name', 'Desconhecida')
                
                await db.execute('''
                    INSERT INTO characters (discord_id, name, realm, region, class, level)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (discord_id, char_name, realm, region, char_class, char.get('level')))
                
        await db.commit()

async def search_active_character(discord_id: str) -> dict | None:
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute('SELECT id, name, realm, class FROM characters WHERE discord_id = ? AND is_active = 1', (discord_id,)) as cursor:
            row = await cursor.fetchone()
            if row:
                return {"id": row[0], "name": row[1], "realm": row[2], "class": row[3]}
            return None
        
async def search_characters(discord_id: str) -> list:
    async with aiosqlite.connect(DB_NAME) as db:
        async with db.execute('SELECT id, name, realm, class FROM characters WHERE discord_id = ?', (discord_id,)) as cursor:
            rows = await cursor.fetchall()
            return [{"id": row[0], "name": row[1], "realm": row[2], "class": row[3]} for row in rows]

async def set_active_character(discord_id: str, char_name: str, char_realm: str):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute('UPDATE characters SET is_active = 0 WHERE discord_id = ?', (discord_id,))
        await db.execute('UPDATE characters SET is_active = 1 WHERE discord_id = ? AND name = ? AND realm = ?', (discord_id, char_name, char_realm))
        await db.commit()

async def add_pending_validation(creator_id: str, guild_id: str, dungeon_name: str, dungeon_level: int, members: list):
    members_str = ",".join(str(m) for m in members)

    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute('''
            INSERT INTO pending_validations (creator_id, guild_id, dungeon_name, dungeon_level, members)
            VALUES (?, ?, ?, ?, ?)
        ''', (creator_id, guild_id, dungeon_name, dungeon_level, members_str))
        await db.commit()