from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import polars as pl
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.contracts.models import InternalBusinessAnalysisRequest
from app.core.config import Settings, get_settings
from app.core.security import (
    require_internal_signature,
    validate_workspace_storage_path,
)
from app.core.storage import ObjectStorageClient
from app.packs.retail.business_analyst import run_business_analysis

router = APIRouter(prefix="/internal", tags=["business"])


@router.post("/business-analysis")
async def create_business_analysis(
    payload: InternalBusinessAnalysisRequest,
    request: Request,
    workspace_header: str | None = Depends(require_internal_signature),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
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

    with tempfile.TemporaryDirectory(prefix="pv-biz-") as tmp_dir:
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
        return run_business_analysis(
            df,
            column_types=payload.column_types,
            column_sub_types=payload.column_sub_types,
            mapping_override=payload.mapping,
        )
