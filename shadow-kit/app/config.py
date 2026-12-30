"""Environment-driven settings for ARTHA Zero-Downtime Shadow Kit."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ShadowSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SHADOW_",
        case_sensitive=False,
        extra="ignore",
    )

    hash_secret: SecretStr = Field(default=SecretStr(""), repr=False)
    hash_key_version: str = "v1"
    admin_token: SecretStr = Field(default=SecretStr(""), repr=False)
    operator_token: SecretStr = Field(default=SecretStr(""), repr=False)
    webhook_hmac_secret: SecretStr = Field(default=SecretStr(""), repr=False)
    local_data_dir: Path = Path("local_data")
    output_dir: Path = Path("output")
    max_file_mb: int = 50
    max_rows: int = 250_000
    retention_days: int = 14


@lru_cache(maxsize=1)
def get_shadow_settings() -> ShadowSettings:
    return ShadowSettings()
