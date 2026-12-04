from __future__ import annotations

import hashlib
import hmac
import posixpath
import re
import time

from fastapi import Depends, HTTPException, Request, status

from app.core.config import Settings, get_settings

HEADER_TIMESTAMP = "x-service-timestamp"
HEADER_SIGNATURE = "x-service-signature"
HEADER_WORKSPACE_ID = "x-workspace-id"

_SAFE_WORKSPACE_RE = re.compile(r"^[a-zA-Z0-9._-]+$")


def sha256_hex(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def build_canonical_input(timestamp: str, method: str, path: str, raw_body: bytes) -> str:
    clean_path = path.split("?", 1)[0]
    return f"{timestamp}.{method.upper()}.{clean_path}.{sha256_hex(raw_body)}"


def sign_internal_request(
    secret: str,
    method: str,
    path: str,
    raw_body: bytes = b"",
    timestamp: str | None = None,
) -> tuple[str, str]:
    ts = timestamp or str(int(time.time()))
    canonical = build_canonical_input(ts, method, path, raw_body)
    signature = hmac.new(secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    return ts, signature


def verify_internal_signature(
    *,
    secret: str,
    timestamp: str | None,
    signature: str | None,
    method: str,
    path: str,
    raw_body: bytes,
    now_seconds: int | None = None,
    max_skew_seconds: int = 60,
) -> bool:
    if not secret or not timestamp or not signature:
        return False
    if not timestamp.isdigit():
        return False

    now = int(time.time()) if now_seconds is None else now_seconds
    if abs(now - int(timestamp)) > max_skew_seconds:
        return False

    _, expected = sign_internal_request(secret, method, path, raw_body, timestamp=timestamp)
    return hmac.compare_digest(signature, expected)


async def require_internal_signature(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> str | None:
    raw_body = await request.body()
    valid = verify_internal_signature(
        secret=settings.internal_service_secret.get_secret_value(),
        timestamp=request.headers.get(HEADER_TIMESTAMP),
        signature=request.headers.get(HEADER_SIGNATURE),
        method=request.method,
        path=request.url.path,
        raw_body=raw_body,
        max_skew_seconds=settings.internal_signature_ttl_seconds,
    )
    if not valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired internal service signature",
        )
    return request.headers.get(HEADER_WORKSPACE_ID)


def validate_workspace_storage_path(workspace_id: str, storage_path: str) -> str:
    """Enforce that any object-storage key stays strictly inside `workspaces/<workspace_id>/`."""
    if not workspace_id or workspace_id in {".", ".."} or not _SAFE_WORKSPACE_RE.match(workspace_id):
        raise ValueError("Invalid workspace_id")

    if "\\" in storage_path or storage_path.startswith("/"):
        raise ValueError("Storage path must be a relative POSIX key")

    normalized = posixpath.normpath(storage_path)
    expected_prefix = f"workspaces/{workspace_id}/"
    if not normalized.startswith(expected_prefix):
        raise ValueError(
            f"Storage path '{storage_path}' violates workspace isolation prefix '{expected_prefix}'"
        )
    return normalized
