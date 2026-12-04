from __future__ import annotations

from arq.jobs import Job as ArqJob
from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.contracts.models import CreateInternalJobRequest, JobAcceptedResponse
from app.core.redis_pool import ensure_arq_pool
from app.core.security import (
    require_internal_signature,
    validate_workspace_storage_path,
)

router = APIRouter(prefix="/internal/jobs", tags=["jobs"])


@router.post(
    "",
    response_model=JobAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def enqueue_job(
    payload: CreateInternalJobRequest,
    request: Request,
    workspace_header: str | None = Depends(require_internal_signature),
) -> JobAcceptedResponse:
    if workspace_header and workspace_header != payload.workspace_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace header mismatch with job payload",
        )

    for key_name in ("raw_path", "source_parquet_path", "target_parquet_path", "target_profile_path"):
        val = payload.params.get(key_name)
        if isinstance(val, str):
            try:
                validate_workspace_storage_path(payload.workspace_id, val)
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(exc),
                ) from exc

    arq_pool = await ensure_arq_pool(request.app)
    if arq_pool is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Redis job queue is unavailable",
        )

    if payload.type == "ping":
        job = await arq_pool.enqueue_job(
            "ping_job",
            job_id=payload.job_id,
            workspace_id=payload.workspace_id,
            params=payload.params,
            _job_id=payload.job_id,
        )
    elif payload.type == "clean":
        job = await arq_pool.enqueue_job(
            "clean_job",
            job_id=payload.job_id,
            workspace_id=payload.workspace_id,
            dataset_version_id=payload.dataset_version_id,
            params=payload.params,
            _job_id=payload.job_id,
        )
    else:
        job = await arq_pool.enqueue_job(
            "ingest_job",
            job_id=payload.job_id,
            workspace_id=payload.workspace_id,
            dataset_version_id=payload.dataset_version_id,
            params=payload.params,
            _job_id=payload.job_id,
        )

    return JobAcceptedResponse(
        job_id=payload.job_id,
        arq_job_id=job.job_id if job else payload.job_id,
        status="queued",
    )


@router.get("/{job_id}")
async def get_job_status(
    job_id: str,
    request: Request,
    _: str | None = Depends(require_internal_signature),
) -> dict[str, object]:
    arq_pool = await ensure_arq_pool(request.app)
    if arq_pool is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Redis job queue is unavailable",
        )

    job = ArqJob(job_id=job_id, redis=arq_pool)
    job_status = await job.status()
    return {
        "job_id": job_id,
        "status": job_status.value,
    }
