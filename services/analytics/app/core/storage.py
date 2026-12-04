from __future__ import annotations

import asyncio
import time
from pathlib import Path

import boto3
from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

from app.contracts.models import ComponentCheck
from app.core.config import Settings
from app.core.security import validate_workspace_storage_path


class ObjectStorageClient:
    def __init__(self, settings: Settings) -> None:
        self._driver = settings.storage_driver
        self._local_root = settings.resolved_local_storage_dir()
        self._bucket = settings.s3_bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key.get_secret_value(),
            aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
            config=BotoConfig(
                s3={"addressing_style": "path" if settings.s3_force_path_style else "virtual"},
                connect_timeout=2,
                read_timeout=5,
                retries={"max_attempts": 1},
            ),
        )

    def _resolve_local_file(self, workspace_id: str, key: str) -> Path:
        normalized = validate_workspace_storage_path(workspace_id, key)
        target = (self._local_root / normalized).resolve()
        if not str(target).startswith(str(self._local_root) + "/") and target != self._local_root:
            raise ValueError("Resolved path escapes local storage root")
        return target

    async def download_to_path(self, workspace_id: str, key: str, dest: Path) -> Path:
        normalized = validate_workspace_storage_path(workspace_id, key)
        if self._driver == "local":
            src = self._resolve_local_file(workspace_id, normalized)
            if not src.exists():
                raise FileNotFoundError(f"Object not found: {normalized}")
            return src

        dest.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(self._client.download_file, self._bucket, normalized, str(dest))
        return dest

    async def upload_file(
        self,
        workspace_id: str,
        key: str,
        src: Path,
        content_type: str = "application/octet-stream",
    ) -> None:
        normalized = validate_workspace_storage_path(workspace_id, key)
        if self._driver == "local":
            target = self._resolve_local_file(workspace_id, normalized)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target != src.resolve():
                await asyncio.to_thread(target.write_bytes, src.read_bytes())
            return

        await asyncio.to_thread(
            self._client.upload_file,
            str(src),
            self._bucket,
            normalized,
            ExtraArgs={"ContentType": content_type},
        )

    async def upload_bytes(
        self,
        workspace_id: str,
        key: str,
        data: bytes,
        content_type: str = "application/json",
    ) -> None:
        normalized = validate_workspace_storage_path(workspace_id, key)
        if self._driver == "local":
            target = self._resolve_local_file(workspace_id, normalized)
            target.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(target.write_bytes, data)
            return

        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self._bucket,
            Key=normalized,
            Body=data,
            ContentType=content_type,
        )

    def _head_bucket_sync(self) -> None:
        self._client.head_bucket(Bucket=self._bucket)

    async def check_health(self) -> ComponentCheck:
        start = time.perf_counter()
        if self._driver == "local":
            try:
                self._local_root.mkdir(parents=True, exist_ok=True)
                return ComponentCheck(
                    status="ok",
                    latency_ms=round((time.perf_counter() - start) * 1000, 2),
                    detail="driver=local",
                )
            except OSError as exc:
                return ComponentCheck(
                    status="error",
                    latency_ms=round((time.perf_counter() - start) * 1000, 2),
                    detail=str(exc)[:200],
                )

        try:
            await asyncio.to_thread(self._head_bucket_sync)
            return ComponentCheck(
                status="ok",
                latency_ms=round((time.perf_counter() - start) * 1000, 2),
                detail="driver=s3",
            )
        except (BotoCoreError, ClientError, OSError) as exc:
            return ComponentCheck(
                status="degraded",
                latency_ms=round((time.perf_counter() - start) * 1000, 2),
                detail=str(exc)[:200],
            )
