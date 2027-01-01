from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", hide_input_in_errors=True)

    database_url: SecretStr = SecretStr(f"sqlite+aiosqlite:///{ROOT / 'antars.db'}")
    media_root: Path = ROOT / "media"
    show_demo_products: bool = True
    catalog_cache_seconds: int = Field(default=60, ge=0, le=3600)
    admin_session_seconds: int = Field(default=28800, ge=60, le=86400)


settings = Settings()
