from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://yt:yt@localhost:5433/yt"
    youtube_api_key: SecretStr = SecretStr("")
    derived_metrics_enabled: bool = False
    app_password: SecretStr = SecretStr("")
    secret_key: SecretStr = SecretStr("")
    alert_webhook_url: SecretStr = SecretStr("")

    quota_general_limit: int = 10_000
    quota_search_limit: int = 100
    quota_stop_ratio: float = 0.9

    models_dir: Path = ROOT_DIR / "models"
    data_dir: Path = ROOT_DIR / "data"
    config_dir: Path = BACKEND_DIR / "config"


@lru_cache
def get_settings() -> Settings:
    return Settings()
