# Mục đích: Task 2.6 — Ghi nhận báo cáo lỗi thu thập nguồn ngoài và cô lập lỗi khỏi Pipeline 1.

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


class ExternalCollectionError(RuntimeError):
    # Ngoại lệ phát sinh khi API bên ngoài hết lượt retry hoặc trả về dữ liệu hỏng
    pass


def record_collection_error(
    reports_dir: Path,
    *,
    source_name: str,
    stage: str,
    error_message: str,
    context: dict[str, Any] | None = None,
) -> Path:
    # Ghi nối tiếp chi tiết lỗi vào file pipeline2_error_log.jsonl để dễ tra cứu
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_file = reports_dir / "pipeline2_error_log.jsonl"
    entry = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_name": source_name,
        "stage": stage,
        "error_message": error_message,
        "context": context or {},
    }
    with report_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return report_file
