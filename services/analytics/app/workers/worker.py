from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Any, ClassVar

import httpx
import polars as pl
from arq.connections import RedisSettings

from app.cleaning.operations import apply_cleaning_steps
from app.contracts.models import CleaningStepModel, JobCallbackPayload
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.security import (
    HEADER_SIGNATURE,
    HEADER_TIMESTAMP,
    HEADER_WORKSPACE_ID,
    sign_internal_request,
    validate_workspace_storage_path,
)
from app.core.storage import ObjectStorageClient
from app.ingest.api_connector import fetch_json_api_to_parquet
from app.ingest.multi_reader import ingest_file_to_parquet
from app.profiling.profiler import profile_dataframe

logger = logging.getLogger(__name__)


async def send_nest_callback(payload: JobCallbackPayload) -> None:
    settings = get_settings()
    path = f"/internal/jobs/{payload.job_id}/done"
    url = f"{settings.nest_callback_base_url.rstrip('/')}{path}"
    raw_body = payload.model_dump_json().encode("utf-8")
    timestamp, signature = sign_internal_request(
        settings.internal_service_secret.get_secret_value(),
        "POST",
        path,
        raw_body,
    )
    headers = {
        "Content-Type": "application/json",
        HEADER_TIMESTAMP: timestamp,
        HEADER_SIGNATURE: signature,
        HEADER_WORKSPACE_ID: payload.workspace_id,
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(url, content=raw_body, headers=headers)
        resp.raise_for_status()


async def ping_job(
    ctx: dict[str, Any],
    *,
    job_id: str,
    workspace_id: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    logger.info("Executing ping_job job_id=%s workspace_id=%s", job_id, workspace_id)
    callback = JobCallbackPayload(
        job_id=job_id,
        workspace_id=workspace_id,
        status="completed",
        metadata={"echo": params.get("message", "pong")},
    )
    try:
        await send_nest_callback(callback)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to deliver callback for job_id=%s: %s", job_id, exc)
    return callback.model_dump()


async def ingest_job(
    ctx: dict[str, Any],
    *,
    job_id: str,
    workspace_id: str,
    dataset_version_id: str | None,
    params: dict[str, Any],
) -> dict[str, Any]:
    logger.info(
        "Starting ingest_job job_id=%s workspace_id=%s version=%s",
        job_id,
        workspace_id,
        dataset_version_id,
    )
    settings = get_settings()
    storage = ObjectStorageClient(settings)

    try:
        parquet_path = validate_workspace_storage_path(workspace_id, str(params["parquet_path"]))
        profile_path = validate_workspace_storage_path(workspace_id, str(params["profile_path"]))
        source_type = str(params.get("source_type") or "file")
        records_path = (
            str(params["records_path"])
            if isinstance(params.get("records_path"), str) and params.get("records_path")
            else None
        )
        sheet_name = (
            str(params["sheet_name"])
            if isinstance(params.get("sheet_name"), str) and params.get("sheet_name")
            else None
        )

        with tempfile.TemporaryDirectory(prefix="pv-ingest-") as tmp_dir:
            tmp_root = Path(tmp_dir)
            local_parquet = tmp_root / "data.parquet"

            if source_type == "api":
                api_url = str(params["api_url"])
                api_method = "POST" if str(params.get("api_method", "GET")).upper() == "POST" else "GET"
                raw_headers = params.get("api_headers")
                api_headers = (
                    {str(k): str(v) for k, v in raw_headers.items()}
                    if isinstance(raw_headers, dict)
                    else None
                )
                api_body = params.get("api_body") if isinstance(params.get("api_body"), dict) else None
                df, raw_size_bytes, parquet_size_bytes, ingest_meta = await fetch_json_api_to_parquet(
                    url=api_url,
                    method=api_method,  # type: ignore[arg-type]
                    headers=api_headers,
                    json_body=api_body,
                    records_path=records_path,
                    parquet_path=local_parquet,
                )
            else:
                raw_path = validate_workspace_storage_path(workspace_id, str(params["raw_path"]))
                filename = str(params.get("filename") or Path(raw_path).name)
                ext = Path(filename).suffix or ".csv"
                local_src = await storage.download_to_path(
                    workspace_id,
                    raw_path,
                    tmp_root / f"input{ext}",
                )
                df, parquet_size_bytes, ingest_meta = ingest_file_to_parquet(
                    local_src,
                    filename,
                    local_parquet,
                    sheet_name=sheet_name,
                    records_path=records_path,
                )
                raw_size_bytes = local_src.stat().st_size

            profile = profile_dataframe(df, size_bytes=raw_size_bytes)

            await storage.upload_file(
                workspace_id,
                parquet_path,
                local_parquet,
                content_type="application/octet-stream",
            )
            await storage.upload_bytes(
                workspace_id,
                profile_path,
                profile.model_dump_json(indent=2).encode("utf-8"),
                content_type="application/json",
            )

        callback = JobCallbackPayload(
            job_id=job_id,
            workspace_id=workspace_id,
            status="completed",
            result_path=profile_path,
            metadata={
                "dataset_version_id": dataset_version_id,
                "parquet_path": parquet_path,
                "profile_path": profile_path,
                "rows": profile.rows,
                "cols": profile.cols,
                "size_bytes": raw_size_bytes,
                "parquet_size_bytes": parquet_size_bytes,
                "dataset_kind": profile.dataset_kind,
                "ingest_meta": ingest_meta,
                "suggested_pack": profile.suggested_packs[0].pack
                if profile.suggested_packs
                else None,
                "columns": [c.model_dump() for c in profile.columns],
            },
        )
    except Exception as exc:
        logger.exception("ingest_job failed job_id=%s", job_id)
        callback = JobCallbackPayload(
            job_id=job_id,
            workspace_id=workspace_id,
            status="failed",
            error=str(exc)[:500],
        )

    try:
        await send_nest_callback(callback)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to deliver ingest callback for job_id=%s: %s", job_id, exc)
    return callback.model_dump()


async def clean_job(
    ctx: dict[str, Any],
    *,
    job_id: str,
    workspace_id: str,
    dataset_version_id: str | None,
    params: dict[str, Any],
) -> dict[str, Any]:
    logger.info(
        "Starting clean_job job_id=%s workspace_id=%s version=%s",
        job_id,
        workspace_id,
        dataset_version_id,
    )
    settings = get_settings()
    storage = ObjectStorageClient(settings)

    try:
        source_parquet = validate_workspace_storage_path(
            workspace_id, str(params["source_parquet_path"])
        )
        target_parquet = validate_workspace_storage_path(
            workspace_id, str(params["target_parquet_path"])
        )
        target_profile = validate_workspace_storage_path(
            workspace_id, str(params["target_profile_path"])
        )

        raw_steps = params.get("steps") or []
        steps = [CleaningStepModel.model_validate(s) for s in raw_steps]
        note = params.get("note")

        with tempfile.TemporaryDirectory(prefix="pv-clean-") as tmp_dir:
            tmp_root = Path(tmp_dir)
            local_src = await storage.download_to_path(
                workspace_id,
                source_parquet,
                tmp_root / "source.parquet",
            )
            df = pl.read_parquet(local_src)
            cleaned_df, report = apply_cleaning_steps(
                df,
                steps,
                note=str(note) if isinstance(note, str) else None,
            )

            local_out = tmp_root / "cleaned.parquet"
            cleaned_df.write_parquet(local_out, compression="zstd")
            parquet_size_bytes = local_out.stat().st_size

            profile = profile_dataframe(cleaned_df, size_bytes=parquet_size_bytes)

            await storage.upload_file(
                workspace_id,
                target_parquet,
                local_out,
                content_type="application/octet-stream",
            )
            await storage.upload_bytes(
                workspace_id,
                target_profile,
                profile.model_dump_json(indent=2).encode("utf-8"),
                content_type="application/json",
            )

        callback = JobCallbackPayload(
            job_id=job_id,
            workspace_id=workspace_id,
            status="completed",
            result_path=target_profile,
            metadata={
                "dataset_version_id": dataset_version_id,
                "parquet_path": target_parquet,
                "profile_path": target_profile,
                "rows": profile.rows,
                "cols": profile.cols,
                "size_bytes": parquet_size_bytes,
                "dataset_kind": profile.dataset_kind,
                "suggested_pack": profile.suggested_packs[0].pack
                if profile.suggested_packs
                else None,
                "columns": [c.model_dump() for c in profile.columns],
                "cleaning_report": report.model_dump(),
            },
        )
    except Exception as exc:
        logger.exception("clean_job failed job_id=%s", job_id)
        callback = JobCallbackPayload(
            job_id=job_id,
            workspace_id=workspace_id,
            status="failed",
            error=str(exc)[:500],
        )

    try:
        await send_nest_callback(callback)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to deliver clean callback for job_id=%s: %s", job_id, exc)
    return callback.model_dump()


async def startup(ctx: dict[str, Any]) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info("Pipeverse Arq worker started (redis=%s)", settings.redis_url)


async def shutdown(ctx: dict[str, Any]) -> None:
    logger.info("Pipeverse Arq worker shutting down")


class WorkerSettings:
    functions: ClassVar[list[Any]] = [ping_job, ingest_job, clean_job]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
