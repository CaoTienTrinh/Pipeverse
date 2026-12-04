from __future__ import annotations

import tempfile
from pathlib import Path

import polars as pl
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.charts.builder import build_chart_payload, build_visual_board
from app.contracts.models import (
    ChartPayloadModel,
    InternalChartRequest,
    InternalVisualBoardRequest,
    VisualBoardResponseModel,
)
from app.core.config import Settings, get_settings
from app.core.security import (
    require_internal_signature,
    validate_workspace_storage_path,
)
from app.core.storage import ObjectStorageClient

router = APIRouter(prefix="/internal", tags=["charts"])


@router.post("/charts", response_model=ChartPayloadModel)
async def create_chart_payload(
    payload: InternalChartRequest,
    request: Request,
    workspace_header: str | None = Depends(require_internal_signature),
    settings: Settings = Depends(get_settings),
) -> ChartPayloadModel:
    if workspace_header and workspace_header != payload.workspace_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace header mismatch",
        )

    try:
        safe_path = validate_workspace_storage_path(
            payload.workspace_id,
            payload.parquet_path,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    storage: ObjectStorageClient | None = getattr(
        request.app.state, "storage_client", None
    )
    if storage is None:
        storage = ObjectStorageClient(settings)

    with tempfile.TemporaryDirectory(prefix="pv-chart-") as tmp_dir:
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

        try:
            df = (
                pl.read_parquet(local_parquet, columns=payload.columns)
                if payload.columns
                else pl.read_parquet(local_parquet)
            )
            return build_chart_payload(
                df,
                kind=payload.kind,
                columns=payload.columns,
                column_types=payload.column_types,
                column_sub_types=payload.column_sub_types,
                options=payload.options,
            )
        except (ValueError, pl.exceptions.ColumnNotFoundError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc


@router.post("/visual-board", response_model=VisualBoardResponseModel)
async def create_visual_board(
    payload: InternalVisualBoardRequest,
    request: Request,
    workspace_header: str | None = Depends(require_internal_signature),
    settings: Settings = Depends(get_settings),
) -> VisualBoardResponseModel:
    if workspace_header and workspace_header != payload.workspace_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace header mismatch",
        )

    try:
        safe_path = validate_workspace_storage_path(
            payload.workspace_id,
            payload.parquet_path,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    storage: ObjectStorageClient | None = getattr(
        request.app.state, "storage_client", None
    )
    if storage is None:
        storage = ObjectStorageClient(settings)

    with tempfile.TemporaryDirectory(prefix="pv-vboard-") as tmp_dir:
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

        df = pl.read_parquet(local_parquet)
        board = build_visual_board(
            df,
            column_types=payload.column_types,
            column_sub_types=payload.column_sub_types,
        )
        return VisualBoardResponseModel.model_validate(board)
