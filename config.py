from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    secretary_bot_token: str
    manager_bot_token: str
    owner_telegram_id: int
    database_url: str
    api_secret: str
    public_base_url: str = ""
    ai_enabled: bool = False


settings = Settings()
