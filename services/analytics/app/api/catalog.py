from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.collectors.catalog_seeds import (
    generate_catalog_dataframe,
    get_catalog_entry,
    list_catalog_metadata,
)
from app.contracts.models import InternalMaterializeCatalogRequest
from app.core.config import Settings, get_settings
from app.core.security import (
    require_internal_signature,
    validate_workspace_storage_path,
)
from app.core.storage import ObjectStorageClient
from app.profiling.profiler import profile_dataframe

router = APIRouter(prefix="/internal/catalog", tags=["catalog"])


@router.get("")
async def get_catalog_items(
    _: str | None = Depends(require_internal_signature),
) -> dict[str, Any]:
    return {"items": list_catalog_metadata()}


@router.get("/{slug}")
async def get_catalog_item_detail(
    slug: str,
    _: str | None = Depends(require_internal_signature),
) -> dict[str, Any]:
    entry = get_catalog_entry(slug)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Catalog dataset '{slug}' not found",
        )
    df = generate_catalog_dataframe(slug)
    preview_rows = df.head(8).to_dicts()
    meta = {k: v for k, v in entry.items() if k != "generator"}
    return {
        "item": meta,
        "sampleRows": preview_rows,
    }


@router.post("/materialize")
async def materialize_catalog_dataset(
    payload: InternalMaterializeCatalogRequest,
    request: Request,
    workspace_header: str | None = Depends(require_internal_signature),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if workspace_header and workspace_header != payload.workspace_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace header mismatch",
        )

    entry = get_catalog_entry(payload.slug)
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Catalog dataset '{payload.slug}' not found",
        )

    try:
        safe_parquet_path = validate_workspace_storage_path(
            payload.workspace_id, payload.parquet_path
        )
        safe_profile_path = validate_workspace_storage_path(
            payload.workspace_id, payload.profile_path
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

    df = generate_catalog_dataframe(payload.slug)

    with tempfile.TemporaryDirectory(prefix="pv-cat-") as tmp_dir:
        local_parquet = Path(tmp_dir) / "catalog.parquet"
        df.write_parquet(local_parquet, compression="zstd")
        size_bytes = local_parquet.stat().st_size
        profile = profile_dataframe(df, size_bytes=size_bytes)

        await storage.upload_file(
            payload.workspace_id,
            safe_parquet_path,
            local_parquet,
            content_type="application/octet-stream",
        )
        await storage.upload_bytes(
            payload.workspace_id,
            safe_profile_path,
            profile.model_dump_json().encode("utf-8"),
            content_type="application/json",
        )

    return {
        "slug": payload.slug,
        "rows": df.height,
        "cols": df.width,
        "size_bytes": size_bytes,
        "profile": profile.model_dump(),
    }
