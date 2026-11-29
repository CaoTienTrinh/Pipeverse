from __future__ import annotations

import json
from typing import Any

from app.schemas.integration import LogSourceStatus, TaskLogPayload, utc_now


def extract_text_from_airflow_log_response(raw_body: str, content_type: str = "") -> str:
    """
    Normalize Airflow 3 structured JSON log payloads or plain-text log responses
    into a clean multi-line string suitable for Log Viewer and AI Layer (C4 Sanitizer).
    """
    if not raw_body:
        return ""

    if "application/json" in content_type.lower() or raw_body.lstrip().startswith("{"):
        try:
            parsed: Any = json.loads(raw_body)
            if isinstance(parsed, dict):
                content = parsed.get("content")
                if isinstance(content, str):
                    return content
                if isinstance(content, list):
                    rendered_lines: list[str] = []
                    for entry in content:
                        if isinstance(entry, str):
                            rendered_lines.append(entry)
                        elif isinstance(entry, dict):
                            ts = entry.get("timestamp", "")
                            lvl = str(entry.get("level", "INFO")).upper()
                            event = entry.get("event") or entry.get("message") or ""
                            err_detail = entry.get("error_detail")
                            prefix = f"[{ts}] {lvl} - " if ts else f"{lvl} - "
                            line = f"{prefix}{event}"
                            if err_detail:
                                line = f"{line}\n{err_detail}"
                            rendered_lines.append(line)
                    return "\n".join(rendered_lines)
        except json.JSONDecodeError:
            pass

    return raw_body


def bound_log_content(
    text: str,
    *,
    max_bytes: int = 512_000,
    tail_lines: int = 500,
    upstream_truncated: bool = False,
) -> tuple[str, bool, int, LogSourceStatus]:
    """
    Enforce bounded log size (~500KB and N tail lines), preserving the end of the log
    where Python tracebacks and failure root-causes appear in Airflow.
    """
    if not text or not text.strip():
        return "", False, 0, LogSourceStatus.EMPTY

    is_truncated = upstream_truncated
    lines = text.splitlines()
    if tail_lines > 0 and len(lines) > tail_lines:
        lines = lines[-tail_lines:]
        is_truncated = True

    bounded_text = "\n".join(lines)
    encoded = bounded_text.encode("utf-8")

    if max_bytes > 0 and len(encoded) > max_bytes:
        # Keep the trailing max_bytes while discarding any partial UTF-8 lead byte
        sliced_bytes = encoded[-max_bytes:]
        bounded_text = sliced_bytes.decode("utf-8", errors="ignore")
        # Drop potentially half-sliced first line if multiple lines exist
        newline_pos = bounded_text.find("\n")
        if newline_pos != -1 and newline_pos < 200:
            bounded_text = bounded_text[newline_pos + 1 :]
        encoded = bounded_text.encode("utf-8")
        is_truncated = True

    status = LogSourceStatus.PARTIAL if is_truncated else LogSourceStatus.SUCCESS
    return bounded_text, is_truncated, len(encoded), status


def build_unavailable_log_payload(
    *,
    dag_id: str,
    run_id: str,
    task_id: str,
    try_number: int,
    error_detail: str,
) -> TaskLogPayload:
    """Construct a safe UNAVAILABLE response when Airflow log fetch fails."""
    return TaskLogPayload(
        dag_id=dag_id,
        run_id=run_id,
        task_id=task_id,
        try_number=try_number,
        content="",
        is_truncated=False,
        byte_length=0,
        source_status=LogSourceStatus.UNAVAILABLE,
        retrieved_at=utc_now(),
        error_detail=error_detail,
    )
