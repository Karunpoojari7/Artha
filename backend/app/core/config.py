"""Application configuration management with secure defaults and environment validation."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_prefix="ARTHA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "ARTHA"
    app_version: str = "0.1.0"
    api_prefix: str = "/v1"

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = True

    database_url: str = Field(
        default="postgresql+psycopg://artha:artha_dev_password@localhost:5432/artha_db",
        repr=False,
    )
    redis_url: str = Field(default="redis://localhost:6379/0", repr=False)
    rabbitmq_url: str = Field(
        default="amqp://artha:artha_dev_password@localhost:5672/",
        repr=False,
    )

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    jwt_secret_key: SecretStr = Field(
        default=SecretStr("CHANGE_ME_LOCAL_DEV_ONLY_MIN_32_CHARS"),
        repr=False,
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        secret = self.jwt_secret_key.get_secret_value()
        if (
            self.env in {"staging", "production"}
            and ("CHANGE_ME" in secret or len(secret) < 32)
        ):
            raise ValueError(
                "ARTHA_JWT_SECRET_KEY must be a non-default secret of at least 32 characters "
                "in staging or production."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
