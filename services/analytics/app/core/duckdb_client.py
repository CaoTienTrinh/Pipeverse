from __future__ import annotations

import time

import duckdb

from app.contracts.models import ComponentCheck


def create_readonly_memory_connection() -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(database=":memory:")
    conn.execute("SET enable_external_access = false")
    return conn


def check_duckdb_health() -> ComponentCheck:
    start = time.perf_counter()
    try:
        conn = create_readonly_memory_connection()
        try:
            row = conn.execute("SELECT 1").fetchone()
            ok = row is not None and row[0] == 1
        finally:
            conn.close()
        return ComponentCheck(
            status="ok" if ok else "error",
            latency_ms=round((time.perf_counter() - start) * 1000, 2),
        )
    except Exception as exc:  # noqa: BLE001
        return ComponentCheck(
            status="error",
            latency_ms=round((time.perf_counter() - start) * 1000, 2),
            detail=str(exc)[:200],
        )
