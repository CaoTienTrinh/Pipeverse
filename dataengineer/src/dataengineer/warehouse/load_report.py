# Mục đích: Task 7 — Đóng gói báo cáo nạp Data Warehouse và đối soát số dòng (inserted + updated == valid, AC-08).

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def build_load_report(
    *,
    batch_id: str,
    target_schema: str,
    target_table: str,
    backend: str,
    stats: dict[str, int],
    duration_ms: float,
) -> dict[str, Any]:
    # Kiểm tra bảo toàn số dòng hợp lệ: tổng thêm mới + cập nhật phải khớp số dòng đưa vào nạp
    reconciled = stats["valid"] == (stats["inserted"] + stats["updated"])
    return {
        "batch_id": batch_id,
        "target": f"{target_schema}.{target_table}",
        "warehouse_backend": backend,
        "rows_valid": stats["valid"],
        "rows_inserted": stats["inserted"],
        "rows_updated": stats["updated"],
        "table_total_after": stats["total_after"],
        "reconciled": reconciled,
        "duration_ms": round(duration_ms, 2),
        "loaded_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
