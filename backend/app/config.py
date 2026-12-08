from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_host: str = "0.0.0.0"
    app_port: int = 8010
    database_url: str = "sqlite:///./garmin_coach.db"
    app_access_pin: str = ""
    app_auth_secret: str = ""
    cors_origins: str = "*"

    garmin_personal_api_key: str = ""
    garmin_api_base_url: str = "https://personal.connectapi.garmin.com"

    gemini_api_key: str = ""
    gemini_large_model: str = "gemini-4-carbon"
    gemini_small_model: str = "gemini-4-neon"

    anthropic_api_key: str = ""
    claude_supervisor_model: str = "claude-sonnet-4-20250514"

    athlete_max_hr: int = 190
    athlete_resting_hr: int = 52


@lru_cache
def get_settings() -> Settings:
    return Settings()
