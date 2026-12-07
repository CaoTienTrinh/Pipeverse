"""Streaming SHA-256 checksums, schema hashes, and batch metadata utilities."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any


def compute_sha256_streaming(file_path: str | Path, chunk_bytes: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with Path(file_path).open("rb") as f:
        while True:
            block = f.read(chunk_bytes)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def compute_schema_hash(columns: list[str]) -> str:
    canonical = "|".join(str(c).strip() for c in columns)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def build_batch_metadata(
    *,
    batch_id: str,
    pipeline_id: str,
    source_name: str,
    source_type: str,
    dataset_group: str,
    files_info: list[dict[str, Any]],
    record_count: int,
    status: str = "stored",
    error_message: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "batch_id": batch_id,
        "pipeline_id": pipeline_id,
        "source_name": source_name,
        "source_type": source_type,
        "dataset_group": dataset_group,
        "ingestion_time": datetime.now(timezone.utc).isoformat(),
        "files": files_info,
        "record_count": int(record_count),
        "status": status,
        "error_message": error_message,
    }
    if extra:
        payload["extra"] = extra
    return payload


def verify_raw_checksum(metadata_path: str | Path) -> bool:
    meta_file = Path(metadata_path)
    with meta_file.open("r", encoding="utf-8") as f:
        meta = json.load(f)
    batch_dir = meta_file.parent
    for entry in meta.get("files", []):
        rel_path = entry["path"]
        expected = entry["checksum_sha256"]
        actual = compute_sha256_streaming(batch_dir / rel_path)
        if actual != expected:
            return False
    return True
