import json
from pathlib import Path

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from sqlalchemy import text
from app.config import config

Base = declarative_base()

engine = create_async_engine(config.db_url, echo=False, future=True)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        migrations = [
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS diamonds INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS game_coins INTEGER NOT NULL DEFAULT 500",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS vr_balance INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS lucky_discount INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS lucky_extra_spins INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS lucky_ad_credit INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS lucky_gift VARCHAR(128)",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS giveaway_notified_id INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS mlbb_user_id VARCHAR(24)",
            "ALTER TABLE users ADD COLUMN IF NOT EXISTS mlbb_zone_id VARCHAR(16)",
            "ALTER TABLE giveaways ADD COLUMN IF NOT EXISTS media_type VARCHAR(16) NOT NULL DEFAULT 'video'",
            "ALTER TABLE giveaways ADD COLUMN IF NOT EXISTS target_channel_id VARCHAR(128)",
            "ALTER TABLE giveaways ADD COLUMN IF NOT EXISTS required_channels TEXT NOT NULL DEFAULT '[]'",
            "ALTER TABLE giveaways ADD COLUMN IF NOT EXISTS post_message_id INTEGER",
            """CREATE TABLE IF NOT EXISTS giveaways (id SERIAL PRIMARY KEY, video_file_id VARCHAR(512) NOT NULL, text TEXT NOT NULL, active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMP NOT NULL DEFAULT NOW())""",
            """CREATE TABLE IF NOT EXISTS giveaway_participants (id SERIAL PRIMARY KEY, giveaway_id INTEGER NOT NULL REFERENCES giveaways(id) ON DELETE CASCADE, telegram_id BIGINT NOT NULL, joined_at TIMESTAMP NOT NULL DEFAULT NOW(), UNIQUE(giveaway_id, telegram_id))""",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS deal_type VARCHAR(16) NOT NULL DEFAULT 'SALE'",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS win_rate VARCHAR(16)",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS main_hero VARCHAR(128)",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS collection_value INTEGER",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS important_skins TEXT NOT NULL DEFAULT '[]'",
            """CREATE TABLE IF NOT EXISTS mlbb_heroes (key VARCHAR(32) PRIMARY KEY, name VARCHAR(96) NOT NULL, role VARCHAR(48) NOT NULL DEFAULT '', image_url TEXT, image_data TEXT, active BOOLEAN NOT NULL DEFAULT TRUE, sort_order INTEGER NOT NULL DEFAULT 0)""",
            """CREATE TABLE IF NOT EXISTS mlbb_skins (key VARCHAR(40) PRIMARY KEY, hero_key VARCHAR(32) NOT NULL REFERENCES mlbb_heroes(key) ON DELETE CASCADE, name VARCHAR(120) NOT NULL, rarity VARCHAR(24) NOT NULL DEFAULT 'basic', image_url TEXT, image_data TEXT, active BOOLEAN NOT NULL DEFAULT TRUE, sort_order INTEGER NOT NULL DEFAULT 0)""",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS collection_legend INTEGER",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS collection_collector INTEGER",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS collection_epic INTEGER",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS top_until TIMESTAMP",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS top_last_ad_at TIMESTAMP",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS marketplace_enabled BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS marketplace_vr_price INTEGER",
            # Existing ACTIVE listings were already published to the channel;
            # surface those same listings in Mini App without charging a second fee.
            "UPDATE listings SET marketplace_enabled=TRUE WHERE status='ACTIVE'",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS promo_level VARCHAR(16) NOT NULL DEFAULT 'NONE'",
            "ALTER TABLE listings ADD COLUMN IF NOT EXISTS promo_until TIMESTAMP",
            """CREATE TABLE IF NOT EXISTS diamond_packages (
                id SERIAL PRIMARY KEY,
                diamonds INTEGER NOT NULL,
                bonus INTEGER NOT NULL DEFAULT 0,
                price INTEGER NOT NULL,
                active BOOLEAN NOT NULL DEFAULT TRUE
            )""",
            """CREATE TABLE IF NOT EXISTS game_events (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                game VARCHAR(32) NOT NULL,
                stake INTEGER NOT NULL,
                reward INTEGER NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT NOW()
            )""",
            """CREATE TABLE IF NOT EXISTS marketplace_orders (
                id SERIAL PRIMARY KEY,
                listing_id INTEGER NOT NULL,
                buyer_id INTEGER NOT NULL,
                seller_id INTEGER NOT NULL,
                price_vr INTEGER NOT NULL,
                status VARCHAR(16) NOT NULL DEFAULT 'PENDING',
                created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                confirmed_at TIMESTAMP
            )""",
            """CREATE TABLE IF NOT EXISTS lucky_spins (
                id SERIAL PRIMARY KEY,
                user_id BIGINT NOT NULL,
                spin_date DATE NOT NULL,
                reward_type VARCHAR(32) NOT NULL,
                reward_value INTEGER NOT NULL DEFAULT 0,
                reward_text VARCHAR(160) NOT NULL DEFAULT '',
                created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                UNIQUE(user_id, spin_date)
            )""",
            "ALTER TABLE marketplace_orders ADD COLUMN IF NOT EXISTS price_som INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE marketplace_orders ADD COLUMN IF NOT EXISTS discount_percent INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE marketplace_orders ADD COLUMN IF NOT EXISTS payment_external_id VARCHAR(64)",
            """CREATE TABLE IF NOT EXISTS marketplace_ads (
                id SERIAL PRIMARY KEY,
                title VARCHAR(160) NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                target_url TEXT,
                active BOOLEAN NOT NULL DEFAULT TRUE
            )""",
            "ALTER TABLE marketplace_ads ADD COLUMN IF NOT EXISTS image_url TEXT",
            "ALTER TABLE marketplace_ads ADD COLUMN IF NOT EXISTS pages TEXT NOT NULL DEFAULT 'home'",
            "ALTER TABLE marketplace_ads ADD COLUMN IF NOT EXISTS starts_at TIMESTAMP",
            "ALTER TABLE marketplace_ads ADD COLUMN IF NOT EXISTS ends_at TIMESTAMP",
            "ALTER TABLE marketplace_ads ADD COLUMN IF NOT EXISTS views INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE marketplace_ads ADD COLUMN IF NOT EXISTS clicks INTEGER NOT NULL DEFAULT 0",
        ]
        for sql in migrations:
            await conn.execute(text(sql))
        # Seed the currently listed 133-hero MLBB original-server roster.
        # Names are preloaded without images so the admin can add official artwork later.
        hero_seed = [
            {"key": "aamon", "name": "Aamon", "sort": 1},
            {"key": "akai", "name": "Akai", "sort": 2},
            {"key": "aldous", "name": "Aldous", "sort": 3},
            {"key": "alice", "name": "Alice", "sort": 4},
            {"key": "alpha", "name": "Alpha", "sort": 5},
            {"key": "alucard", "name": "Alucard", "sort": 6},
            {"key": "angela", "name": "Angela", "sort": 7},
            {"key": "argus", "name": "Argus", "sort": 8},
            {"key": "arlott", "name": "Arlott", "sort": 9},
            {"key": "atlas", "name": "Atlas", "sort": 10},
            {"key": "aulus", "name": "Aulus", "sort": 11},
            {"key": "aurora", "name": "Aurora", "sort": 12},
            {"key": "badang", "name": "Badang", "sort": 13},
            {"key": "balmond", "name": "Balmond", "sort": 14},
            {"key": "bane", "name": "Bane", "sort": 15},
            {"key": "barats", "name": "Barats", "sort": 16},
            {"key": "baxia", "name": "Baxia", "sort": 17},
            {"key": "beatrix", "name": "Beatrix", "sort": 18},
            {"key": "belerick", "name": "Belerick", "sort": 19},
            {"key": "benedetta", "name": "Benedetta", "sort": 20},
            {"key": "brody", "name": "Brody", "sort": 21},
            {"key": "bruno", "name": "Bruno", "sort": 22},
            {"key": "carmilla", "name": "Carmilla", "sort": 23},
            {"key": "cecilion", "name": "Cecilion", "sort": 24},
            {"key": "chang-e", "name": "Chang'e", "sort": 25},
            {"key": "chip", "name": "Chip", "sort": 26},
            {"key": "chou", "name": "Chou", "sort": 27},
            {"key": "cici", "name": "Cici", "sort": 28},
            {"key": "claude", "name": "Claude", "sort": 29},
            {"key": "clint", "name": "Clint", "sort": 30},
            {"key": "cyclops", "name": "Cyclops", "sort": 31},
            {"key": "diggie", "name": "Diggie", "sort": 32},
            {"key": "dyrroth", "name": "Dyrroth", "sort": 33},
            {"key": "edith", "name": "Edith", "sort": 34},
            {"key": "esmeralda", "name": "Esmeralda", "sort": 35},
            {"key": "estes", "name": "Estes", "sort": 36},
            {"key": "eudora", "name": "Eudora", "sort": 37},
            {"key": "fanny", "name": "Fanny", "sort": 38},
            {"key": "faramis", "name": "Faramis", "sort": 39},
            {"key": "floryn", "name": "Floryn", "sort": 40},
            {"key": "franco", "name": "Franco", "sort": 41},
            {"key": "fredrinn", "name": "Fredrinn", "sort": 42},
            {"key": "freya", "name": "Freya", "sort": 43},
            {"key": "gatotkaca", "name": "Gatotkaca", "sort": 44},
            {"key": "gloo", "name": "Gloo", "sort": 45},
            {"key": "gord", "name": "Gord", "sort": 46},
            {"key": "granger", "name": "Granger", "sort": 47},
            {"key": "grock", "name": "Grock", "sort": 48},
            {"key": "guinevere", "name": "Guinevere", "sort": 49},
            {"key": "gusion", "name": "Gusion", "sort": 50},
            {"key": "hanabi", "name": "Hanabi", "sort": 51},
            {"key": "hanzo", "name": "Hanzo", "sort": 52},
            {"key": "harith", "name": "Harith", "sort": 53},
            {"key": "harley", "name": "Harley", "sort": 54},
            {"key": "hayabusa", "name": "Hayabusa", "sort": 55},
            {"key": "helcurt", "name": "Helcurt", "sort": 56},
            {"key": "hilda", "name": "Hilda", "sort": 57},
            {"key": "hirara", "name": "Hirara", "sort": 58},
            {"key": "hylos", "name": "Hylos", "sort": 59},
            {"key": "irithel", "name": "Irithel", "sort": 60},
            {"key": "ixia", "name": "Ixia", "sort": 61},
            {"key": "jawhead", "name": "Jawhead", "sort": 62},
            {"key": "johnson", "name": "Johnson", "sort": 63},
            {"key": "joy", "name": "Joy", "sort": 64},
            {"key": "julian", "name": "Julian", "sort": 65},
            {"key": "kadita", "name": "Kadita", "sort": 66},
            {"key": "kagura", "name": "Kagura", "sort": 67},
            {"key": "kaja", "name": "Kaja", "sort": 68},
            {"key": "kalea", "name": "Kalea", "sort": 69},
            {"key": "karina", "name": "Karina", "sort": 70},
            {"key": "karrie", "name": "Karrie", "sort": 71},
            {"key": "khaleed", "name": "Khaleed", "sort": 72},
            {"key": "khufra", "name": "Khufra", "sort": 73},
            {"key": "kimmy", "name": "Kimmy", "sort": 74},
            {"key": "lancelot", "name": "Lancelot", "sort": 75},
            {"key": "lapu-lapu", "name": "Lapu-Lapu", "sort": 76},
            {"key": "layla", "name": "Layla", "sort": 77},
            {"key": "leomord", "name": "Leomord", "sort": 78},
            {"key": "lesley", "name": "Lesley", "sort": 79},
            {"key": "ling", "name": "Ling", "sort": 80},
            {"key": "lolita", "name": "Lolita", "sort": 81},
            {"key": "lukas", "name": "Lukas", "sort": 82},
            {"key": "lunox", "name": "Lunox", "sort": 83},
            {"key": "luo-yi", "name": "Luo Yi", "sort": 84},
            {"key": "lylia", "name": "Lylia", "sort": 85},
            {"key": "marcel", "name": "Marcel", "sort": 86},
            {"key": "martis", "name": "Martis", "sort": 87},
            {"key": "masha", "name": "Masha", "sort": 88},
            {"key": "mathilda", "name": "Mathilda", "sort": 89},
            {"key": "melissa", "name": "Melissa", "sort": 90},
            {"key": "minotaur", "name": "Minotaur", "sort": 91},
            {"key": "minsitthar", "name": "Minsitthar", "sort": 92},
            {"key": "miya", "name": "Miya", "sort": 93},
            {"key": "moskov", "name": "Moskov", "sort": 94},
            {"key": "nana", "name": "Nana", "sort": 95},
            {"key": "natalia", "name": "Natalia", "sort": 96},
            {"key": "natan", "name": "Natan", "sort": 97},
            {"key": "nolan", "name": "Nolan", "sort": 98},
            {"key": "novaria", "name": "Novaria", "sort": 99},
            {"key": "obsidia", "name": "Obsidia", "sort": 100},
            {"key": "odette", "name": "Odette", "sort": 101},
            {"key": "paquito", "name": "Paquito", "sort": 102},
            {"key": "pharsa", "name": "Pharsa", "sort": 103},
            {"key": "phoveus", "name": "Phoveus", "sort": 104},
            {"key": "popol-and-kupa", "name": "Popol and Kupa", "sort": 105},
            {"key": "rafaela", "name": "Rafaela", "sort": 106},
            {"key": "roger", "name": "Roger", "sort": 107},
            {"key": "ruby", "name": "Ruby", "sort": 108},
            {"key": "saber", "name": "Saber", "sort": 109},
            {"key": "selena", "name": "Selena", "sort": 110},
            {"key": "silvanna", "name": "Silvanna", "sort": 111},
            {"key": "sora", "name": "Sora", "sort": 112},
            {"key": "sun", "name": "Sun", "sort": 113},
            {"key": "suyou", "name": "Suyou", "sort": 114},
            {"key": "terizla", "name": "Terizla", "sort": 115},
            {"key": "thamuz", "name": "Thamuz", "sort": 116},
            {"key": "tigreal", "name": "Tigreal", "sort": 117},
            {"key": "uranus", "name": "Uranus", "sort": 118},
            {"key": "vale", "name": "Vale", "sort": 119},
            {"key": "valentina", "name": "Valentina", "sort": 120},
            {"key": "valir", "name": "Valir", "sort": 121},
            {"key": "vexana", "name": "Vexana", "sort": 122},
            {"key": "wanwan", "name": "Wanwan", "sort": 123},
            {"key": "x-borg", "name": "X.Borg", "sort": 124},
            {"key": "xavier", "name": "Xavier", "sort": 125},
            {"key": "yi-sun-shin", "name": "Yi Sun-shin", "sort": 126},
            {"key": "yin", "name": "Yin", "sort": 127},
            {"key": "yu-zhong", "name": "Yu Zhong", "sort": 128},
            {"key": "yve", "name": "Yve", "sort": 129},
            {"key": "zetian", "name": "Zetian", "sort": 130},
            {"key": "zhask", "name": "Zhask", "sort": 131},
            {"key": "zhuxin", "name": "Zhuxin", "sort": 132},
            {"key": "zilong", "name": "Zilong", "sort": 133},
        ]
        await conn.execute(text("""
            INSERT INTO mlbb_heroes (key, name, role, image_url, image_data, active, sort_order)
            VALUES (:key, :name, '', NULL, NULL, TRUE, :sort)
            ON CONFLICT (key) DO NOTHING
        """), hero_seed)

        # Full MLBB catalogue snapshot, synced from MLBBDex / the community wiki.
        # Keep admin visibility and uploaded artwork when refreshing seeded metadata.
        seed_path = Path(__file__).resolve().parent.parent / "data" / "mlbb_catalog_seed.json"
        if seed_path.exists():
            catalogue = json.loads(seed_path.read_text(encoding="utf-8"))
            await conn.execute(text("""
                INSERT INTO mlbb_heroes (key, name, role, image_url, image_data, active, sort_order)
                VALUES (:key, :name, :role, :image_url, NULL, TRUE, :sort)
                ON CONFLICT (key) DO UPDATE SET
                    name=EXCLUDED.name,
                    role=EXCLUDED.role,
                    image_url=COALESCE(mlbb_heroes.image_url, EXCLUDED.image_url),
                    image_data=mlbb_heroes.image_data,
                    sort_order=EXCLUDED.sort_order
            """), catalogue["heroes"])
            await conn.execute(text("""
                INSERT INTO mlbb_skins (key, hero_key, name, rarity, image_url, image_data, active, sort_order)
                VALUES (:key, :hero_key, :name, :rarity, :image_url, NULL, TRUE, :sort)
                ON CONFLICT (key) DO UPDATE SET
                    hero_key=EXCLUDED.hero_key,
                    name=EXCLUDED.name,
                    rarity=EXCLUDED.rarity,
                    image_url=COALESCE(mlbb_skins.image_url, EXCLUDED.image_url),
                    image_data=mlbb_skins.image_data,
                    sort_order=EXCLUDED.sort_order
            """), catalogue["skins"])
        await conn.execute(text("INSERT INTO diamond_packages (diamonds,bonus,price) SELECT * FROM (VALUES (86,0,12000),(172,8,23000),(257,15,34000),(514,40,65000),(1050,100,125000),(2195,250,250000)) v(diamonds,bonus,price) WHERE NOT EXISTS (SELECT 1 FROM diamond_packages)"))
    # Seed default settings
    from app.services.settings_service import settings_service
    from app.config import DEFAULT_SETTINGS
    defaults=dict(DEFAULT_SETTINGS)
    defaults.update({"vr_som_rate":"20","marketplace_listing_price_vr":"100","promo_top_vr":"50","promo_vip_vr":"100","promo_ultra_vr":"200"})
    await settings_service.seed_defaults(defaults)


async def get_session() -> AsyncSession:
    async with async_session() as session:
        yield session