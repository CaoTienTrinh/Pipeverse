from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parents[4]
_ROOT_ENV = _REPO_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    analytics_host: str = "127.0.0.1"
    analytics_port: int = 8000
    log_level: str = "INFO"

    redis_url: str = "redis://127.0.0.1:6379/0"

    storage_driver: Literal["local", "s3"] = "local"
    local_storage_dir: str = ".local-storage"

    s3_endpoint: str = "http://127.0.0.1:9000"
    s3_region: str = "us-east-1"
    s3_access_key: SecretStr = SecretStr("minioadmin")
    s3_secret_key: SecretStr = SecretStr("minioadmin_dev_secret")
    s3_bucket: str = "pipeverse-data"
    s3_force_path_style: bool = True

    internal_service_secret: SecretStr = SecretStr(
        "change-me-to-a-long-random-hmac-secret-in-production-32chars"
    )
    nest_callback_base_url: str = "http://127.0.0.1:4000"
    internal_signature_ttl_seconds: int = 60

    def resolved_local_storage_dir(self) -> Path:
        raw = Path(self.local_storage_dir)
        if raw.is_absolute():
            return raw
        return (_REPO_ROOT / raw).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
