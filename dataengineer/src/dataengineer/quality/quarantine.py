"""Quarantine storage for rejected/invalid records (docs/dataengineer-docs.md §6-8 & Phase 1 MD C3)."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

import pandas as pd

from dataengineer.common.config_loader import get_storage_path


class QuarantineManager:
    """Persists rejected records rather than silently dropping them (CRISP-ML(Q) §3.1.5)."""

    def __init__(self, contract: dict[str, Any]) -> None:
        self.quarantine_dir = get_storage_path(contract, "quarantine_dir", create=True)

    @staticmethod
    def _make_quarantine_id(batch_id: str, table_name: str, idx: int, rule: str) -> str:
        raw = f"{batch_id}|{table_name}|{idx}|{rule}"
        return "q_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    def store_rejected(
        self,
        df_rejected: pd.DataFrame,
        *,
        batch_id: str,
        table_name: str,
        rule_violated: str,
        reason: str,
        key_cols: list[str] | None = None,
    ) -> tuple[Path | None, list[dict[str, Any]]]:
        if df_rejected.empty:
            return None, []

        now_iso = datetime.now(timezone.utc).isoformat()
        records: list[dict[str, Any]] = []

        for idx, (_, row) in enumerate(df_rejected.iterrows()):
            row_dict = {
                k: (None if pd.isna(v) else str(v) if isinstance(v, pd.Timestamp) else v)
                for k, v in row.to_dict().items()
            }
            if key_cols:
                rec_key = "|".join(str(row_dict.get(k, "")) for k in key_cols)
            else:
                rec_key = str(row_dict.get("order_id") or row_dict.get("osm_id") or idx)

            raw_lng = row_dict.get("lng") if row_dict.get("lng") is not None else row_dict.get("longitude")
            raw_lat = row_dict.get("lat") if row_dict.get("lat") is not None else row_dict.get("latitude")
            try:
                lng_val = float(raw_lng) if raw_lng is not None else None
                lat_val = float(raw_lat) if raw_lat is not None else None
            except (TypeError, ValueError):
                lng_val, lat_val = None, None

            records.append(
                {
                    "quarantine_id": self._make_quarantine_id(batch_id, table_name, idx, rule_violated),
                    "batch_id": batch_id,
                    "table_name": table_name,
                    "record_key": rec_key,
                    "city_std": str(row_dict.get("city_std") or row_dict.get("city") or ""),
                    "lng": lng_val,
                    "lat": lat_val,
                    "rule_violated": rule_violated,
                    "reason": reason,
                    "raw_payload_json": json.dumps(row_dict, ensure_ascii=False, default=str),
                    "quarantined_at": now_iso,
                }
            )

        out_df = pd.DataFrame(records)
        out_path = self.quarantine_dir / f"{batch_id}_{rule_violated.lower()}.parquet"
        out_df.to_parquet(out_path, index=False)
        return out_path, records
