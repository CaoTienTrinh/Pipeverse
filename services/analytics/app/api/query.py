from __future__ import annotations

import datetime as dt
import tempfile
from pathlib import Path
from typing import Any

import duckdb
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.core.security import (
    require_internal_signature,
    validate_workspace_storage_path,
)
from app.core.storage import ObjectStorageClient

router = APIRouter(prefix="/internal", tags=["query"])


class PreviewQueryRequest(BaseModel):
    workspace_id: str
    parquet_path: str
    page: int = Field(default=1, ge=1)
    limit: int = Field(default=20, ge=1, le=100)


class PreviewQueryResponse(BaseModel):
    columns: list[str]
    rows: list[dict[str, Any]]
    total_rows: int
    page: int
    limit: int


def _serialize_cell(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


@router.post("/query", response_model=PreviewQueryResponse)
async def execute_preview_query(
    payload: PreviewQueryRequest,
    request: Request,
    workspace_header: str | None = Depends(require_internal_signature),
    settings: Settings = Depends(get_settings),
) -> PreviewQueryResponse:
    if workspace_header and workspace_header != payload.workspace_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace header mismatch",
        )

    try:
        safe_path = validate_workspace_storage_path(payload.workspace_id, payload.parquet_path)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    storage: ObjectStorageClient | None = getattr(request.app.state, "storage_client", None)
    if storage is None:
        storage = ObjectStorageClient(settings)

    offset = (payload.page - 1) * payload.limit

    with tempfile.TemporaryDirectory(prefix="pv-preview-") as tmp_dir:
        try:
            local_parquet = await storage.download_to_path(
                payload.workspace_id,
                safe_path,
                Path(tmp_dir) / "data.parquet",
            )
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Parquet file not found",
            ) from exc

        conn = duckdb.connect(database=":memory:")
        try:
            total_row = conn.execute(
                "SELECT COUNT(*) FROM read_parquet(?)",
                [str(local_parquet)],
            ).fetchone()
            total_rows = int(total_row[0]) if total_row else 0

            cursor = conn.execute(
                "SELECT * FROM read_parquet(?) LIMIT ? OFFSET ?",
                [str(local_parquet), payload.limit, offset],
            )
            col_names = [desc[0] for desc in (cursor.description or [])]
            raw_rows = cursor.fetchall()
        finally:
            conn.close()

    formatted_rows = [
        {col: _serialize_cell(val) for col, val in zip(col_names, row, strict=False)}
        for row in raw_rows
    ]

    return PreviewQueryResponse(
        columns=col_names,
        rows=formatted_rows,
        total_rows=total_rows,
        page=payload.page,
        limit=payload.limit,
    )
