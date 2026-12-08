# Mục đích: Lưu giữ nguyên bản gốc vào `original/`, bản trích xuất vào `extracted/` và ghi `metadata.json` (Task 3).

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
    # Quản lý ghi dữ liệu gốc theo cấu trúc: raw_storage/<pipeline_id>/<source_name>/<batch_id>/

    def __init__(self, contract: dict[str, Any]) -> None:
        self.contract = contract
        self.raw_root = get_storage_path(contract, "raw_storage_dir", create=True)

    def _prepare_batch_dir(self, pipeline_id: str, source_name: str, batch_id: str) -> Path:
        # Tạo thư mục riêng cho từng batch; chặn tuyệt đối việc ghi đè lên thư mục original/ cũ
        batch_dir = self.raw_root / pipeline_id / source_name / batch_id
        if (batch_dir / "original").exists():
            raise FileExistsError(f"Thư mục Raw Batch đã tồn tại (cấm ghi đè bản gốc): {batch_dir}")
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

        # Bước 1: Bảo toàn nguyên vẹn phản hồi API hoặc file gốc trong thư mục original/
        if raw_bytes is not None:
            orig_target.write_bytes(raw_bytes)
        elif source_file_path is not None and source_file_path.exists():
            shutil.copy2(source_file_path, orig_target)
        else:
            df.to_csv(orig_target, index=False, encoding="utf-8")

        # Lưu thêm truy vấn gốc (ví dụ request.overpassql) nếu có để phục vụ truy vết
        if extra_files:
            for rel_name, content in extra_files.items():
                (batch_dir / rel_name).write_text(content, encoding="utf-8")

        # Bước 2: Tính checksum SHA-256 trên file gốc vừa lưu
        checksum = compute_sha256_streaming(orig_target)

        # Bước 3: Lưu bảng dữ liệu đã trích sang Apache Parquet nén Snappy kèm 2 cột truy vết nguồn
        extracted_df = df.copy()
        extracted_df["batch_id"] = batch_id
        extracted_df["source_file"] = original_filename
        extracted_parquet = batch_dir / "extracted" / "records.parquet"
        extracted_df.to_parquet(extracted_parquet, index=False, compression="snappy")

        # Bước 4: Ghi thông tin quản lý lô vào metadata.json với trạng thái khởi tạo 'stored'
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
        # Ghi nhận lô thu thập thất bại với trạng thái 'failed' để không chuyển sang bước xử lý sau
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
