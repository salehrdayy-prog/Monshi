import asyncpg
from config import settings

pool: asyncpg.Pool | None = None


async def connect_db() -> None:
    global pool
    pool = await asyncpg.create_pool(
        dsn=settings.database_url,
        min_size=1,
        max_size=5,
        command_timeout=30,
        ssl="require" if "render.com" in settings.database_url else None,
    )
    async with pool.acquire() as conn:
        await conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            telegram_id BIGINT PRIMARY KEY,
            username TEXT,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS notes (
            id BIGSERIAL PRIMARY KEY,
            owner_id BIGINT NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id BIGSERIAL PRIMARY KEY,
            owner_id BIGINT NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            is_done BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS reminders (
            id BIGSERIAL PRIMARY KEY,
            owner_id BIGINT NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            remind_at TIMESTAMPTZ NOT NULL,
            sent_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS auto_replies (
            id BIGSERIAL PRIMARY KEY,
            owner_id BIGINT NOT NULL,
            trigger_text TEXT NOT NULL,
            reply_text TEXT NOT NULL,
            is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS idx_auto_replies_owner
            ON auto_replies(owner_id, is_enabled);
        CREATE TABLE IF NOT EXISTS auto_reply_steps (
            id BIGSERIAL PRIMARY KEY,
            rule_id BIGINT NOT NULL REFERENCES auto_replies(id) ON DELETE CASCADE,
            step_order INTEGER NOT NULL,
            trigger_text TEXT NOT NULL,
            reply_text TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE(rule_id, step_order)
        );
        CREATE TABLE IF NOT EXISTS business_reply_sessions (
            business_connection_id TEXT NOT NULL,
            chat_id BIGINT NOT NULL,
            rule_id BIGINT NOT NULL REFERENCES auto_replies(id) ON DELETE CASCADE,
            next_step_order INTEGER NOT NULL,
            expected_message_id BIGINT NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (business_connection_id, chat_id)
        );
        CREATE INDEX IF NOT EXISTS idx_auto_reply_steps_rule
            ON auto_reply_steps(rule_id, step_order);
        CREATE TABLE IF NOT EXISTS auto_reply_options (
            id BIGSERIAL PRIMARY KEY,
            rule_id BIGINT NOT NULL REFERENCES auto_replies(id) ON DELETE CASCADE,
            step_order INTEGER NOT NULL,
            trigger_text TEXT NOT NULL,
            reply_text TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE(rule_id, step_order, trigger_text)
        );
        CREATE INDEX IF NOT EXISTS idx_auto_reply_options_rule_step
            ON auto_reply_options(rule_id, step_order);
        INSERT INTO settings(key, value) VALUES ('secretary_enabled', 'true')
        ON CONFLICT (key) DO NOTHING;
        INSERT INTO settings(key, value) VALUES ('auto_reply_enabled', 'true')
        ON CONFLICT (key) DO NOTHING;
        """)


async def close_db() -> None:
    if pool:
        await pool.close()


def db_pool() -> asyncpg.Pool:
    if pool is None:
        raise RuntimeError("Database is not connected")
    return pool


async def get_setting(key: str, default: str = "") -> str:
    value = await db_pool().fetchval("SELECT value FROM settings WHERE key=$1", key)
    return value if value is not None else default


async def set_setting(key: str, value: str) -> None:
    await db_pool().execute(
        """INSERT INTO settings(key,value) VALUES($1,$2)
           ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value""",
        key, value
    )
