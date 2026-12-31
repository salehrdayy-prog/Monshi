import hmac
from fastapi import FastAPI, Header, HTTPException
from database import get_setting, db_pool
from config import settings

app = FastAPI(title="SALEH Personal Secretary API", version="0.1.0")


@app.get("/health")
async def health():
    await db_pool().fetchval("SELECT 1")
    return {"ok": True, "database": "connected"}


@app.get("/api/status")
async def status(x_api_secret: str | None = Header(default=None)):
    if not x_api_secret or not hmac.compare_digest(x_api_secret, settings.api_secret):
        raise HTTPException(status_code=401, detail="Unauthorized")
    enabled = await get_setting("secretary_enabled", "true")
    users = await db_pool().fetchval("SELECT COUNT(*) FROM users")
    return {"secretary_enabled": enabled == "true", "users": users}
