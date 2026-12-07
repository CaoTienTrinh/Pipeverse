"""Batch ID and Pipeline Run ID generators."""

from __future__ import annotations

from datetime import datetime, timezone
import re
import uuid


def _sanitize_token(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip().lower()).strip("_")


def generate_batch_id(source_name: str, tag: str | None = None) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    short_uid = uuid.uuid4().hex[:6]
    src = _sanitize_token(source_name)
    if tag:
        return f"{src}_{_sanitize_token(tag)}_{ts}_{short_uid}"
    return f"{src}_{ts}_{short_uid}"


def generate_run_id(pipeline_name: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    short_uid = uuid.uuid4().hex[:8]
    return f"run_{_sanitize_token(pipeline_name)}_{ts}_{short_uid}"
