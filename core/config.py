from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", hide_input_in_errors=True)

    database_url: SecretStr = SecretStr(f"sqlite+aiosqlite:///{ROOT / 'antars.db'}")
    media_root: Path = ROOT / "media"
    show_demo_products: bool = True
    catalog_cache_seconds: int = Field(default=60, ge=0, le=3600)
    admin_session_seconds: int = Field(default=28800, ge=60, le=86400)
    redis_url: SecretStr | None = None
    amqp_url: SecretStr | None = None
    email_enabled: bool = False
    email_not_before: int = Field(default=0, ge=0)
    email_max_age_seconds: int = Field(default=86400, ge=900, le=604800)
    email_verification_secret: SecretStr | None = None
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: Literal["starttls", "tls"] = "starttls"
    smtp_username: SecretStr | None = None
    smtp_password: SecretStr | None = None
    email_from: str = ""

    @field_validator("redis_url", "amqp_url", "email_verification_secret", "smtp_username", "smtp_password", mode="before")
    @classmethod
    def empty_is_none(cls, value):
        return None if value == "" else value

    @model_validator(mode="after")
    def check_infrastructure(self):
        for value, schemes in ((self.redis_url, ("redis", "rediss")),
                               (self.amqp_url, ("amqp", "amqps"))):
            if value:
                try:
                    parsed = urlsplit(value.get_secret_value())
                    if parsed.scheme not in schemes or not parsed.hostname:
                        raise ValueError()
                except ValueError:
                    raise ValueError("Проверьте REDIS_URL / AMQP_URL") from None
        if bool(self.smtp_username) != bool(self.smtp_password):
            raise ValueError("SMTP_USERNAME и SMTP_PASSWORD задаются вместе")
        if self.email_enabled:
            from email.headerregistry import Address
            try:
                sender = Address(addr_spec=self.email_from)
                if not sender.username or not sender.domain:
                    raise ValueError()
            except Exception:
                raise ValueError("Укажите один корректный EMAIL_FROM") from None
            if (not self.amqp_url or not self.smtp_host or not self.email_not_before
                    or not self.email_verification_secret
                    or len(self.email_verification_secret.get_secret_value()) < 32):
                raise ValueError("Для EMAIL_ENABLED нужны AMQP_URL, SMTP_HOST, EMAIL_FROM, "
                                 "EMAIL_NOT_BEFORE и EMAIL_VERIFICATION_SECRET (от 32 символов)")
        return self


settings = Settings()
