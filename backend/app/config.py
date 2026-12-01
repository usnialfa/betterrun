from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_api_key: str = ""

    database_url: str = "sqlite:///./betterrun.db"

    # Garmin Connect Personal API
    garmin_personal_api_key: str = ""
    garmin_api_base_url: str = "https://personal.connectapi.garmin.com"

    # Strava API v3
    strava_client_id: str = ""
    strava_client_secret: str = ""
    strava_redirect_uri: str = "http://localhost:8000/api/v1/auth/strava/callback"
    strava_webhook_verify_token: str = "betterrun-strava-verify"

    # Athlete physiological defaults for TRIMP / training load estimation
    athlete_max_hr: int = 190
    athlete_resting_hr: int = 52

    # Scheduler
    sync_interval_minutes: int = 30
    enable_scheduler: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
