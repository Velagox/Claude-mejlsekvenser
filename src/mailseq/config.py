from __future__ import annotations

from enum import Enum
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class HubSpotAuthMethod(str, Enum):
    PRIVATE_APP = "private_app"
    OAUTH = "oauth"


def _default_data_dir() -> Path:
    return Path.home() / ".config" / "mailseq"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    data_dir: Path = Field(default_factory=_default_data_dir, alias="MAILSEQ_DATA_DIR")
    master_key: str | None = Field(default=None, alias="MAILSEQ_MASTER_KEY")
    debug: bool = Field(default=False, alias="MAILSEQ_DEBUG")

    gmail_client_secrets: Path = Field(
        default=Path("./credentials/gmail_client_secret.json"),
        alias="GMAIL_CLIENT_SECRETS",
    )
    gmail_from_address: str | None = Field(default=None, alias="GMAIL_FROM_ADDRESS")
    gmail_daily_limit: int = Field(default=500, alias="GMAIL_DAILY_LIMIT")

    hubspot_auth_method: HubSpotAuthMethod = Field(
        default=HubSpotAuthMethod.PRIVATE_APP, alias="HUBSPOT_AUTH_METHOD"
    )
    hubspot_private_app_token: str | None = Field(
        default=None, alias="HUBSPOT_PRIVATE_APP_TOKEN"
    )
    hubspot_client_id: str | None = Field(default=None, alias="HUBSPOT_CLIENT_ID")
    hubspot_client_secret: str | None = Field(default=None, alias="HUBSPOT_CLIENT_SECRET")
    hubspot_redirect_uri: str = Field(
        default="http://localhost:8765/hubspot/callback", alias="HUBSPOT_REDIRECT_URI"
    )

    def ensure_data_dir(self) -> Path:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return self.data_dir

    @property
    def tokens_path(self) -> Path:
        return self.data_dir / "tokens.enc"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "mailseq.sqlite"

    @property
    def db_url(self) -> str:
        return f"sqlite:///{self.db_path}"


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings_for_tests() -> None:
    global _settings
    _settings = None
