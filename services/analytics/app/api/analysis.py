from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import polars as pl
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.analysis.basic.anomaly import run_detect_anomaly
from app.analysis.basic.compare_groups import run_compare_groups
from app.analysis.basic.correlate import run_correlate
from app.analysis.basic.describe_stats import run_describe_stats
from app.cleaning.advisor import suggest_cleaning_from_profile
from app.contracts.models import (
    DatasetProfile,
    InternalAnomalyRequest,
    InternalCompareGroupsRequest,
    InternalCorrelateRequest,
    InternalDescribeStatsRequest,
    InternalSuggestCleaningRequest,
)
from app.core.config import Settings, get_settings
from app.core.security import (
    require_internal_signature,
    validate_workspace_storage_path,
)
from app.core.storage import ObjectStorageClient
from app.profiling.profiler import profile_dataframe

router = APIRouter(prefix="/internal", tags=["analysis"])


async def _load_workspace_parquet(
    *,
    request: Request,
    settings: Settings,
    workspace_header: str | None,
    workspace_id: str,
    parquet_path: str,
) -> pl.DataFrame:
    if workspace_header and workspace_header != workspace_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace header mismatch",
        )

    try:
        safe_path = validate_workspace_storage_path(workspace_id, parquet_path)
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

    with tempfile.TemporaryDirectory(prefix="pv-stats-") as tmp_dir:
        try:
            local_parquet = await storage.download_to_path(
                workspace_id,
                safe_path,
                Path(tmp_dir) / "data.parquet",
            )
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Parquet file not found",
            ) from exc

        return pl.read_parquet(local_parquet)


@router.post("/analysis/describe-stats")
async def describe_stats_endpoint(
    payload: InternalDescribeStatsRequest,
    request: Request,
    workspace_header: str | None = Depends(require_internal_signature),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    df = await _load_workspace_parquet(
        request=request,
        settings=settings,
        workspace_header=workspace_header,
        workspace_id=payload.workspace_id,
        parquet_path=payload.parquet_path,
    )
    try:
        return run_describe_stats(
            df,
            columns=payload.columns,
            column_types=payload.column_types,
            column_sub_types=payload.column_sub_types,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/analysis/compare-groups")
async def compare_groups_endpoint(
    payload: InternalCompareGroupsRequest,
    request: Request,
    workspace_header: str | None = Depends(require_internal_signature),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    df = await _load_workspace_parquet(
        request=request,
        settings=settings,
        workspace_header=workspace_header,
        workspace_id=payload.workspace_id,
        parquet_path=payload.parquet_path,
    )
    try:
        return run_compare_groups(
            df,
            value_column=payload.value_column,
            group_column=payload.group_column,
            test=payload.test,
            alpha=payload.alpha,
            column_types=payload.column_types,
            column_sub_types=payload.column_sub_types,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/analysis/correlate")
async def correlate_endpoint(
    payload: InternalCorrelateRequest,
    request: Request,
    workspace_header: str | None = Depends(require_internal_signature),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    df = await _load_workspace_parquet(
        request=request,
        settings=settings,
        workspace_header=workspace_header,
        workspace_id=payload.workspace_id,
        parquet_path=payload.parquet_path,
    )
    try:
        return run_correlate(
            df,
            x_column=payload.x_column,
            y_column=payload.y_column,
            columns=payload.columns,
            method=payload.method,
            alpha=payload.alpha,
            column_types=payload.column_types,
            column_sub_types=payload.column_sub_types,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/analysis/detect-anomaly")
async def detect_anomaly_endpoint(
    payload: InternalAnomalyRequest,
    request: Request,
    workspace_header: str | None = Depends(require_internal_signature),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    df = await _load_workspace_parquet(
        request=request,
        settings=settings,
        workspace_header=workspace_header,
        workspace_id=payload.workspace_id,
        parquet_path=payload.parquet_path,
    )
    try:
        return run_detect_anomaly(
            df,
            value_column=payload.value_column,
            time_column=payload.time_column,
            label_columns=payload.label_columns,
            method=payload.method,
            sensitivity=payload.sensitivity,
            max_anomalies=payload.max_anomalies,
            column_types=payload.column_types,
            column_sub_types=payload.column_sub_types,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/cleaning/suggest")
async def suggest_cleaning_endpoint(
    payload: InternalSuggestCleaningRequest,
    request: Request,
    workspace_header: str | None = Depends(require_internal_signature),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if payload.profile is not None:
        parsed_profile = DatasetProfile.model_validate(payload.profile)
        return suggest_cleaning_from_profile(parsed_profile)

    df = await _load_workspace_parquet(
        request=request,
        settings=settings,
        workspace_header=workspace_header,
        workspace_id=payload.workspace_id,
        parquet_path=payload.parquet_path,
    )
    computed_profile = profile_dataframe(df)
    return suggest_cleaning_from_profile(computed_profile)
