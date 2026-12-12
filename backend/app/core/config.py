from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "AI SSH AGENT"
    app_env: Literal["development", "test", "production"] = "development"
    app_debug: bool = False
    app_host: str = "0.0.0.0"  # noqa: S104
    app_port: int = 8000

    jwt_secret_key: str = Field(default="dev-only-insecure-jwt-secret-change-in-production-64bytes")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # Base64-encoded 32-byte key for AES-256-GCM envelope encryption.
    credential_master_key: str = Field(default="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")

    cookie_secure: bool = False
    cors_origins: str = "http://localhost:5173,http://localhost:8080"

    database_url: str = "postgresql+asyncpg://sshagent:sshagent@localhost:5432/sshagent"
    db_echo: bool = False
    db_pool_size: int = 10
    db_max_overflow: int = 20

    redis_url: str = "redis://localhost:6379/0"

    ssh_connect_timeout_seconds: int = 15
    ssh_keepalive_interval_seconds: int = 30
    ssh_max_concurrent_per_server: int = 5
    ssh_max_output_bytes: int = 262_144
    sftp_max_transfer_bytes: int = 52_428_800

    agent_max_tool_calls: int = 20
    agent_max_duration_seconds: int = 300
    agent_max_retries: int = 2
    agent_approval_ttl_minutes: int = 30

    monitoring_poll_interval_seconds: int = 15

    @field_validator("cors_origins")
    @classmethod
    def _strip_cors(cls, value: str) -> str:
        return value.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def validate_production_secrets(self) -> None:
        """Fail fast when weak placeholder secrets are used in production."""
        if self.app_env != "production":
            return
        if "CHANGE_ME" in self.jwt_secret_key or "dev-only" in self.jwt_secret_key:
            raise ValueError("JWT_SECRET_KEY must be set to a strong secret in production.")
        if (
            "CHANGE_ME" in self.credential_master_key
            or self.credential_master_key == "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
        ):
            raise ValueError(
                "CREDENTIAL_MASTER_KEY must be set to a 32-byte base64 key in production."
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
