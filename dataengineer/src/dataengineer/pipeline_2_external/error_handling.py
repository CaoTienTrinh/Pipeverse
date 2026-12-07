"""Task 2.6 — Error isolation, retry diagnostics, and structured error reporting."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


class ExternalCollectionError(RuntimeError):
    """Raised when an external source exhausts retries or returns malformed payload."""


def record_collection_error(
    reports_dir: Path,
    *,
    source_name: str,
    stage: str,
    error_message: str,
    context: dict[str, Any] | None = None,
) -> Path:
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_file = reports_dir / "pipeline2_error_log.jsonl"
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source_name": source_name,
        "stage": stage,
        "error_message": error_message,
        "context": context or {},
    }
    with report_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return report_file
