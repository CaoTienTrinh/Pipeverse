from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    minio_endpoint: str = "localhost:9100"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "lade-lakehouse"
    minio_secure: bool = False

    prefect_api_url: str = "http://localhost:4200/api"
    webhook_secret: str = "dev-webhook-secret"

    lade_data_dir: str = "LaDe"
    configs_dir: str = "configs"
    storage_dir: str = "storage"
    raw_storage_dir: str = "storage/raw_storage"
    duckdb_path: str = "storage/warehouse.duckdb"

    def resolve_lade_dir(self) -> Path:
        return Path(self.lade_data_dir).resolve()

    def resolve_configs_dir(self) -> Path:
        return Path(self.configs_dir).resolve()

    def resolve_storage_dir(self) -> Path:
        p = Path(self.storage_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    def resolve_raw_storage_dir(self) -> Path:
        p = Path(self.raw_storage_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    def resolve_duckdb_path(self) -> Path:
        p = Path(self.duckdb_path).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
