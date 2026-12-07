"""Task 3 — Immutable Raw Storage Writer with SHA-256 checksum & metadata.json (AC-04, AC-10)."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
from typing import Any

import pandas as pd

from dataengineer.common.base_collector import RawBatchResult
from dataengineer.common.config_loader import get_storage_path
from dataengineer.common.metadata import build_batch_metadata, compute_schema_hash, compute_sha256_streaming


class RawStorageWriter:
    """Persists raw payloads immutably under raw_storage/<pipeline_id>/<source_name>/<batch_id>/."""

    def __init__(self, contract: dict[str, Any]) -> None:
        self.contract = contract
        self.raw_root = get_storage_path(contract, "raw_storage_dir", create=True)

    def _prepare_batch_dir(self, pipeline_id: str, source_name: str, batch_id: str) -> Path:
        batch_dir = self.raw_root / pipeline_id / source_name / batch_id
        if (batch_dir / "original").exists():
            raise FileExistsError(f"Immutable raw batch directory already exists: {batch_dir}")
        (batch_dir / "original").mkdir(parents=True, exist_ok=False)
        (batch_dir / "extracted").mkdir(parents=True, exist_ok=True)
        return batch_dir

    def write_dataframe_batch(
        self,
        *,
        batch_id: str,
        pipeline_id: str,
        source_name: str,
        source_type: str,
        dataset_group: str,
        df: pd.DataFrame,
        raw_bytes: bytes | None = None,
        source_file_path: Path | None = None,
        original_filename: str = "payload.csv",
        extra_files: dict[str, str] | None = None,
        extra_meta: dict[str, Any] | None = None,
    ) -> RawBatchResult:
        batch_dir = self._prepare_batch_dir(pipeline_id, source_name, batch_id)
        orig_target = batch_dir / "original" / original_filename

        if raw_bytes is not None:
            orig_target.write_bytes(raw_bytes)
        elif source_file_path is not None and source_file_path.exists():
            shutil.copy2(source_file_path, orig_target)
        else:
            df.to_csv(orig_target, index=False, encoding="utf-8")

        if extra_files:
            for rel_name, text_content in extra_files.items():
                (batch_dir / rel_name).write_text(text_content, encoding="utf-8")

        checksum = compute_sha256_streaming(orig_target)

        extracted_df = df.copy()
        extracted_df["batch_id"] = batch_id
        extracted_df["source_file"] = original_filename
        extracted_parquet = batch_dir / "extracted" / "records.parquet"
        extracted_df.to_parquet(extracted_parquet, index=False)

        files_info = [
            {
                "path": f"original/{original_filename}",
                "format": orig_target.suffix.lstrip(".") or "raw",
                "size_bytes": orig_target.stat().st_size,
                "checksum_sha256": checksum,
                "schema_hash": compute_schema_hash(list(df.columns)),
            }
        ]
        meta = build_batch_metadata(
            batch_id=batch_id,
            pipeline_id=pipeline_id,
            source_name=source_name,
            source_type=source_type,
            dataset_group=dataset_group,
            files_info=files_info,
            record_count=len(df),
            status="stored",
            extra=extra_meta,
        )
        meta_path = batch_dir / "metadata.json"
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

        return RawBatchResult(
            batch_id=batch_id,
            pipeline_id=pipeline_id,
            source_name=source_name,
            dataset_group=dataset_group,
            status="stored",
            record_count=len(df),
            batch_dir=batch_dir,
            original_file=orig_target,
            extracted_parquet=extracted_parquet,
            checksum_sha256=checksum,
            metadata_path=meta_path,
            extra=extra_meta or {},
        )

    def write_failed_batch(
        self,
        *,
        batch_id: str,
        pipeline_id: str,
        source_name: str,
        source_type: str,
        dataset_group: str,
        error_message: str,
    ) -> RawBatchResult:
        batch_dir = self._prepare_batch_dir(pipeline_id, source_name, batch_id)
        meta = build_batch_metadata(
            batch_id=batch_id,
            pipeline_id=pipeline_id,
            source_name=source_name,
            source_type=source_type,
            dataset_group=dataset_group,
            files_info=[],
            record_count=0,
            status="failed",
            error_message=error_message,
        )
        meta_path = batch_dir / "metadata.json"
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        return RawBatchResult(
            batch_id=batch_id,
            pipeline_id=pipeline_id,
            source_name=source_name,
            dataset_group=dataset_group,
            status="failed",
            record_count=0,
            batch_dir=batch_dir,
            original_file=None,
            extracted_parquet=None,
            checksum_sha256="",
            metadata_path=meta_path,
            error_message=error_message,
        )
