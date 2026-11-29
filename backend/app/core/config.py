from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_PATH = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Centralized configuration for Pipeverse Platform DB & Airflow 3 Integration."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Platform Database ---
    database_url: str = Field(
        default="postgresql+asyncpg://pipeverse:pipeverse_secret@localhost:5432/pipeverse_db",
        alias="DATABASE_URL",
    )
    database_echo: bool = Field(default=False, alias="DATABASE_ECHO")

    # --- Apache Airflow 3.x REST API ---
    airflow_base_url: str = Field(
        default="http://localhost:8080",
        alias="AIRFLOW_BASE_URL",
    )
    airflow_api_version: str = Field(
        default="v2",
        alias="AIRFLOW_API_VERSION",
    )
    airflow_admin_username: str = Field(
        default="admin",
        alias="AIRFLOW_ADMIN_USERNAME",
    )
    airflow_admin_password: str = Field(
        default="admin",
        alias="AIRFLOW_ADMIN_PASSWORD",
    )

    # --- Defensive HTTP / Resilience ---
    airflow_connect_timeout_sec: float = Field(
        default=5.0,
        alias="AIRFLOW_CONNECT_TIMEOUT_SEC",
    )
    airflow_read_timeout_sec: float = Field(
        default=15.0,
        alias="AIRFLOW_READ_TIMEOUT_SEC",
    )
    airflow_max_retries: int = Field(
        default=3,
        alias="AIRFLOW_MAX_RETRIES",
    )
    airflow_retry_backoff_sec: float = Field(
        default=0.5,
        alias="AIRFLOW_RETRY_BACKOFF_SEC",
    )
    airflow_rate_limit_rps: float = Field(
        default=10.0,
        alias="AIRFLOW_RATE_LIMIT_RPS",
    )

    # --- Bounded Log Retrieval ---
    airflow_log_max_bytes: int = Field(
        default=512_000,
        alias="AIRFLOW_LOG_MAX_BYTES",
    )
    airflow_log_tail_lines: int = Field(
        default=500,
        alias="AIRFLOW_LOG_TAIL_LINES",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
