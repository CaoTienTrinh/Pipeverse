from __future__ import annotations

from fastapi import APIRouter, Depends

from app.contracts.models import DomainPackDescriptor
from app.core.security import require_internal_signature
from app.packs.base import pack_registry

router = APIRouter(prefix="/internal", tags=["packs"])


@router.get("/packs")
async def list_packs(
    _: str | None = Depends(require_internal_signature),
) -> dict[str, list[DomainPackDescriptor]]:
    return {"packs": pack_registry.list_descriptors()}
