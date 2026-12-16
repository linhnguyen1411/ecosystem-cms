from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql://postgres:postgres@localhost:5432/real_estate_ai"
    auth_secret: str = "dev-auth-secret-change-me"
    app_url: str = "http://localhost:5173"
    ip_hash_salt: str = "change-me-in-env"
    default_ai_mode: str = "db-settings"
    cors_origins: str = "http://localhost:5173,http://localhost:3100"
    env: str = "development"
    media_root: str = ""
    trust_proxy_hops: int = 0
    site_url: str = ""
    site_domain: str = ""
    brand_name: str = ""
    hotline: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    get_settings.cache_clear()
