# Mục đích: Theo dõi lịch sử chuyển đổi 6 trạng thái của từng Batch (`stored -> cleaned -> transformed -> validated -> loaded` | `failed`).

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any

from dataengineer.common.batch import VALID_BATCH_STATUSES
from dataengineer.common.config_loader import get_storage_path


class BatchStatusTracker:
    # Lưu vết trạng thái từng batch vào `batch_status_registry.json` phục vụ tra cứu nhanh (AC-10)

    def __init__(self, contract: dict[str, Any]) -> None:
        self.registry_file = get_storage_path(contract, "reports_dir", create=True) / "batch_status_registry.json"

    def _load_all(self) -> dict[str, Any]:
        if not self.registry_file.exists():
            return {}
        return json.loads(self.registry_file.read_text(encoding="utf-8"))

    def update(
        self,
        batch_id: str,
        *,
        status: str,
        pipeline_id: str | None = None,
        source_name: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if status not in VALID_BATCH_STATUSES:
            raise ValueError(f"Trạng thái batch không hợp lệ: {status}")

        data = self._load_all()
        entry = data.get(batch_id, {"batch_id": batch_id, "history": []})
        if pipeline_id:
            entry["pipeline_id"] = pipeline_id
        if source_name:
            entry["source_name"] = source_name

        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        entry["status"] = status
        entry["updated_at"] = now_iso
        if details:
            entry.update(details)
        entry["history"].append({"status": status, "timestamp": now_iso})

        data[batch_id] = entry
        self.registry_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        return entry

    def get(self, batch_id: str) -> dict[str, Any] | None:
        return self._load_all().get(batch_id)
