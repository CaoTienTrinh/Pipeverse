# Mục đích: Tính mã kiểm tra toàn vẹn SHA-256 theo luồng (không tốn RAM) và đóng gói metadata.json chuẩn.

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from .batch import VALID_BATCH_STATUSES


def compute_sha256_streaming(file_path: str | Path, chunk_bytes: int = 1024 * 1024) -> str:
    # Đọc file theo từng khối 1MB để tính SHA-256 an toàn cho cả file lớn hàng GB
    h = hashlib.sha256()
    with Path(file_path).open("rb") as f:
        while chunk := f.read(chunk_bytes):
            h.update(chunk)
    return h.hexdigest()


def compute_schema_hash(columns: list[str]) -> str:
    # Tạo chữ ký ngắn đại diện cho danh sách tên cột của bảng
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
    # Kiểm tra trạng thái hợp lệ trước khi tạo metadata chuẩn cho Raw Storage
    if status not in VALID_BATCH_STATUSES:
        raise ValueError(f"Trạng thái batch không hợp lệ: {status}. Chỉ nhận: {VALID_BATCH_STATUSES}")

    payload: dict[str, Any] = {
        "batch_id": batch_id,
        "pipeline_id": pipeline_id,
        "source_name": source_name,
        "source_type": source_type,
        "dataset_group": dataset_group,
        "ingestion_time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "files": files_info,
        "record_count": int(record_count),
        "status": status,
        "error_message": error_message,
    }
    if extra:
        payload["extra"] = extra
    return payload


def verify_raw_checksum(metadata_path: str | Path) -> bool:
    # Đối chiếu lại SHA-256 của file gốc trong original/ so với lúc mới lưu (AC-04)
    meta_file = Path(metadata_path)
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    batch_dir = meta_file.parent
    for entry in meta.get("files", []):
        actual = compute_sha256_streaming(batch_dir / entry["path"])
        if actual != entry["checksum_sha256"]:
            return False
    return True
