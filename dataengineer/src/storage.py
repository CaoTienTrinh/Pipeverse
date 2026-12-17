from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from minio import Minio

from src.config import Settings


class MinioStorageClient:
    def __init__(self, settings: Settings) -> None:
        self._bucket = settings.minio_bucket
        self._client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )

    @property
    def bucket(self) -> str:
        return self._bucket

    def ensure_bucket(self) -> None:
        if not self._client.bucket_exists(self._bucket):
            self._client.make_bucket(self._bucket)

    def upload_file(
        self,
        local_path: str | Path,
        object_key: str,
        content_type: str = "application/octet-stream",
    ) -> dict[str, Any]:
        self.ensure_bucket()
        path = Path(local_path)
        result = self._client.fput_object(
            self._bucket,
            object_key,
            str(path),
            content_type=content_type,
        )
        return {
            "bucket": self._bucket,
            "object_key": object_key,
            "etag": result.etag,
            "size_bytes": path.stat().st_size,
        }

    def upload_bytes(
        self,
        data: bytes,
        object_key: str,
        content_type: str = "application/json",
    ) -> dict[str, Any]:
        self.ensure_bucket()
        buf = io.BytesIO(data)
        result = self._client.put_object(
            self._bucket,
            object_key,
            buf,
            length=len(data),
            content_type=content_type,
        )
        return {
            "bucket": self._bucket,
            "object_key": object_key,
            "etag": result.etag,
            "size_bytes": len(data),
        }

    def download_file(self, object_key: str, dest_path: str | Path) -> Path:
        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        self._client.fget_object(self._bucket, object_key, str(dest))
        return dest

    def list_objects(self, prefix: str = "") -> list[dict[str, Any]]:
        self.ensure_bucket()
        items: list[dict[str, Any]] = []
        for obj in self._client.list_objects(self._bucket, prefix=prefix, recursive=True):
            items.append(
                {
                    "object_key": obj.object_name,
                    "size_bytes": obj.size,
                    "last_modified": (
                        obj.last_modified.isoformat() if obj.last_modified else None
                    ),
                }
            )
        return items

    def ping(self) -> bool:
        self.ensure_bucket()
        return self._client.bucket_exists(self._bucket)
