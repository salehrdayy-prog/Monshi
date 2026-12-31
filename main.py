import asyncio
import logging
import uvicorn
from config import settings
from database import connect_db, close_db
from secretary_bot import run_secretary
from manager_bot import run_manager
from api_server import app

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


async def main():
    await connect_db()
    server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=10000, log_level="info"))
    try:
        await asyncio.gather(
            server.serve(),
            run_secretary(),
            run_manager(),
        )
    finally:
        await close_db()


if __name__ == "__main__":
    required = [
        settings.secretary_bot_token,
        settings.manager_bot_token,
        settings.owner_telegram_id,
        settings.database_url,
        settings.api_secret,
    ]
    asyncio.run(main())
