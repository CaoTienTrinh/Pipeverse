from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import require_internal_signature

router = APIRouter(prefix="/internal", tags=["ai"])


@router.post("/ask")
async def ask_dataset(
    _: str | None = Depends(require_internal_signature),
) -> dict[str, str]:
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="AI NL-to-DuckDB endpoint will be implemented in Phase 6",
    )
