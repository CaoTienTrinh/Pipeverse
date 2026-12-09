from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, status

from src.config import get_settings
from src.quality import evaluate_table_contract, list_contracts
from src.warehouse import DuckDBWarehouse

router = APIRouter(prefix="/api/v1/quality", tags=["data-quality"])


@router.get("/contracts")
def get_quality_contracts() -> dict[str, Any]:
    contracts = list_contracts()
    return {
        "count": len(contracts),
        "contracts": [c.model_dump() for c in contracts],
    }


@router.post("/check/{table_name}")
def run_quality_check(
    table_name: str,
    schema_name: str = Query(default="bronze"),
    max_quarantine_rows: int = Query(default=5000, ge=1, le=50000),
) -> dict[str, Any]:
    settings = get_settings()
    try:
        report = evaluate_table_contract(
            settings.resolve_duckdb_path(),
            table_name=table_name,
            schema_name=schema_name,
            max_quarantine_rows=max_quarantine_rows,
        )
        return report.model_dump()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get("/runs")
def list_quality_runs(
    table_name: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
) -> dict[str, Any]:
    settings = get_settings()
    wh = DuckDBWarehouse(settings.resolve_duckdb_path())
    runs = wh.list_quality_runs(table_name=table_name, limit=limit)
    return {"count": len(runs), "runs": runs}


@router.get("/drift")
def list_schema_drift_events(
    table_name: str | None = Query(default=None),
    breaking_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=500),
) -> dict[str, Any]:
    settings = get_settings()
    wh = DuckDBWarehouse(settings.resolve_duckdb_path())
    events = wh.list_drift_events(
        table_name=table_name,
        breaking_only=breaking_only,
        limit=limit,
    )
    return {"count": len(events), "events": events}


@router.get("/quarantine/{table_name}")
def inspect_quarantined_rows(
    table_name: str,
    limit: int = Query(default=100, ge=1, le=1000),
) -> dict[str, Any]:
    settings = get_settings()
    wh = DuckDBWarehouse(settings.resolve_duckdb_path())
    return wh.get_quarantine_rows(table_name, limit=limit)
