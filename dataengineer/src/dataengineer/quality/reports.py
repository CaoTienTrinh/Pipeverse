"""Cleaning & Validation report generator (`data/reports/`)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from dataengineer.common.config_loader import get_storage_path


class QualityReporter:
    """Writes structured Cleaning, Validation, and Load JSON reports to `data/reports/`."""

    def __init__(self, contract: dict[str, Any]) -> None:
        self.reports_dir = get_storage_path(contract, "reports_dir", create=True)

    @staticmethod
    def build_rule_summary(
        *,
        batch_id: str,
        table_name: str,
        rule_name: str,
        rows_checked: int,
        rows_failed: int,
    ) -> dict[str, Any]:
        rate = round(rows_failed / rows_checked, 6) if rows_checked > 0 else 0.0
        return {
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
