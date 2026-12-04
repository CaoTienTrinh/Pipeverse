from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from app.contracts.models import ComponentCheck
from app.core.config import get_settings
from app.core.security import (
    HEADER_SIGNATURE,
    HEADER_TIMESTAMP,
    HEADER_WORKSPACE_ID,
    sign_internal_request,
    validate_workspace_storage_path,
)
from app.main import create_app


class _FakeArqPool:
    def __init__(self) -> None:
        self.enqueued: list[tuple[str, dict[str, object]]] = []

    async def ping(self) -> bool:
        return True

    async def enqueue_job(self, func_name: str, **kwargs: object) -> SimpleNamespace:
        self.enqueued.append((func_name, kwargs))
        return SimpleNamespace(job_id=str(kwargs.get("_job_id", "arq-1")))

    async def aclose(self) -> None:
        return None


class _FakeStorage:
    async def check_health(self) -> ComponentCheck:
        return ComponentCheck(status="ok", latency_ms=1.0)


def _signed_headers(
    method: str,
    path: str,
    body: bytes = b"",
    workspace_id: str | None = None,
) -> dict[str, str]:
    secret = get_settings().internal_service_secret.get_secret_value()
    ts, sig = sign_internal_request(secret, method, path, body)
    headers = {
        HEADER_TIMESTAMP: ts,
        HEADER_SIGNATURE: sig,
    }
    if workspace_id:
        headers[HEADER_WORKSPACE_ID] = workspace_id
    return headers


def test_workspace_storage_path_guard() -> None:
    assert (
        validate_workspace_storage_path("ws_1", "workspaces/ws_1/raw/file.csv")
        == "workspaces/ws_1/raw/file.csv"
    )
    with pytest.raises(ValueError):
        validate_workspace_storage_path("ws_1", "workspaces/ws_2/raw/file.csv")
    with pytest.raises(ValueError):
        validate_workspace_storage_path("ws_1", "workspaces/ws_1/../../etc/passwd")
    with pytest.raises(ValueError):
        validate_workspace_storage_path("../ws_1", "workspaces/ws_1/raw/file.csv")


async def test_health_rejects_unsigned_requests() -> None:
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/internal/health")
    assert resp.status_code == 401


async def test_health_accepts_signed_request() -> None:
    app = create_app()
    app.state.arq_pool = _FakeArqPool()
    app.state.storage_client = _FakeStorage()

    transport = ASGITransport(app=app)
    headers = _signed_headers("GET", "/internal/health")
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/internal/health", headers=headers)

    assert resp.status_code == 200
    data = resp.json()
    assert data["service"] == "pipeverse-analytics"
    assert data["status"] == "ok"
    assert data["checks"]["duckdb"]["status"] == "ok"
    assert data["checks"]["redis"]["status"] == "ok"


async def test_enqueue_ping_job_and_reject_path_traversal() -> None:
    app = create_app()
    fake_pool = _FakeArqPool()
    app.state.arq_pool = fake_pool
    app.state.storage_client = _FakeStorage()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "job_id": "job_001",
            "workspace_id": "ws_alpha",
            "type": "ping",
            "params": {"message": "hello"},
        }
        raw = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            **_signed_headers("POST", "/internal/jobs", raw, workspace_id="ws_alpha"),
        }
        resp = await client.post("/internal/jobs", content=raw, headers=headers)
        assert resp.status_code == 202
        assert resp.json()["status"] == "queued"
        assert len(fake_pool.enqueued) == 1

        bad_payload = {
            "job_id": "job_002",
            "workspace_id": "ws_alpha",
            "type": "ingest",
            "params": {"raw_path": "workspaces/ws_beta/raw/secret.csv"},
        }
        bad_raw = json.dumps(bad_payload).encode("utf-8")
        bad_headers = {
            "Content-Type": "application/json",
            **_signed_headers("POST", "/internal/jobs", bad_raw, workspace_id="ws_alpha"),
        }
        bad_resp = await client.post("/internal/jobs", content=bad_raw, headers=bad_headers)
        assert bad_resp.status_code == 400
