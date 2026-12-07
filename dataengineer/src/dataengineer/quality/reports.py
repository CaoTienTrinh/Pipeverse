"""Cleaning, Validation, and Data Quality (`dq_result`) report generator."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

from dataengineer.common.config_loader import get_storage_path


class QualityReporter:
    """Writes JSON audit reports and formats `metadata.dq_result` rows for UC2."""

    def __init__(self, contract: dict[str, Any]) -> None:
        self.reports_dir = get_storage_path(contract, "reports_dir", create=True)

    @staticmethod
    def build_dq_row(
        *,
        run_id: str,
        batch_id: str,
        table_name: str,
        rule_name: str,
        rows_checked: int,
        rows_failed: int,
    ) -> dict[str, Any]:
        dq_id = "dq_" + hashlib.sha256(
            f"{run_id}|{batch_id}|{table_name}|{rule_name}".encode("utf-8")
        ).hexdigest()[:16]
        rate = round(rows_failed / rows_checked, 6) if rows_checked > 0 else 0.0
        return {
            "dq_id": dq_id,
            "run_id": run_id,
            "batch_id": batch_id,
            "table_name": table_name,
            "rule_name": rule_name,
            "rows_checked": int(rows_checked),
            "rows_failed": int(rows_failed),
            "fail_rate": rate,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    def write_report(self, filename: str, payload: dict[str, Any]) -> Path:
        out_path = self.reports_dir / filename
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
        return out_path
