"""Shared utilities for Multi-Source Data Ingestion & Processing."""

from .base_collector import BaseCollector, RawBatchResult
from .batch import generate_batch_id, generate_run_id
from .config_loader import PROJECT_ROOT, get_storage_path, load_contract, load_yaml, resolve_city_std
from .logger import get_logger
from .metadata import build_batch_metadata, compute_schema_hash, compute_sha256_streaming, verify_raw_checksum

__all__ = [
    "BaseCollector",
    "RawBatchResult",
    "PROJECT_ROOT",
    "build_batch_metadata",
    "compute_schema_hash",
    "compute_sha256_streaming",
    "generate_batch_id",
    "generate_run_id",
    "get_logger",
    "get_storage_path",
    "load_contract",
    "load_yaml",
    "resolve_city_std",
    "verify_raw_checksum",
]
