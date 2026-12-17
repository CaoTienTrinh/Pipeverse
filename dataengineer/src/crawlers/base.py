from __future__ import annotations

import hashlib
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal

import yaml

try:
    import httpx
except ImportError:  # pragma: no cover - optional fallback for minimal local Python
    httpx = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

BatchStatus = Literal["running", "stored", "parsed", "loaded", "failed"]
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class CrawlError(RuntimeError):
    """Raised when an external API request fails after retries."""


class NonJsonResponseError(CrawlError):
    """Raised when an API returns a non-JSON payload (e.g. HTML/XML gateway error)."""

    def __init__(self, message: str, *, raw_body: bytes, status_code: int, url: str) -> None:
        super().__init__(message)
        self.raw_body = raw_body
        self.status_code = status_code
        self.url = url


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def generate_batch_id(source_name: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    clean = source_name.strip().lower().replace("-", "_")
    return f"{clean}_{ts}"


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_source_config(source_name: str, configs_dir: str | Path) -> dict[str, Any]:
    cfg_path = Path(configs_dir).resolve() / "sources" / f"{source_name}.yaml"
    if not cfg_path.exists():
        raise FileNotFoundError(f"Source config not found: {cfg_path}")
    with cfg_path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML source config in {cfg_path}")
    return data


@dataclass
class RawFileRecord:
    path: str
    format: str
    size_bytes: int
    checksum_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "format": self.format,
            "size_bytes": self.size_bytes,
            "checksum_sha256": self.checksum_sha256,
        }


@dataclass
class HttpResponsePayload:
    url: str
    status_code: int
    body: bytes
    content_type: str


class HttpClientHelper:
    """
    Resilient HTTP helper for Pipeline 2 Public APIs.
    - Supports retry with exponential/list backoff (default 3 retries).
    - Rotates across mirror endpoints when multiple URLs are supplied (Overpass API).
    - Validates JSON responses cleanly and exposes raw error payload for audit.
    """

    def __init__(
        self,
        *,
        user_agent: str = "PipeverseDataEngineer/0.1",
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
        backoff_seconds: list[float] | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        transport_fn: Callable[..., HttpResponsePayload] | None = None,
    ) -> None:
        self.user_agent = user_agent
        self.timeout_seconds = float(timeout_seconds)
        self.max_retries = max(1, int(max_retries))
        self.backoff_seconds = backoff_seconds or [2.0, 5.0, 10.0]
        self._sleep = sleep_fn
        self._transport = transport_fn or self._default_transport

    def _default_transport(
        self,
        *,
        method: str,
        url: str,
        params: dict[str, Any] | None = None,
        form_data: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 60.0,
    ) -> HttpResponsePayload:
        req_headers = {"User-Agent": self.user_agent, **(headers or {})}

        if httpx is not None:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                if method.upper() == "POST":
                    resp = client.post(url, data=form_data, params=params, headers=req_headers)
                else:
                    resp = client.get(url, params=params, headers=req_headers)
                return HttpResponsePayload(
                    url=str(resp.url),
                    status_code=resp.status_code,
                    body=resp.content,
                    content_type=resp.headers.get("content-type", ""),
                )

        # Lightweight stdlib fallback when httpx is not installed
        full_url = url
        if params:
            query_str = urllib.parse.urlencode(params, doseq=True)
            sep = "&" if "?" in full_url else "?"
            full_url = f"{full_url}{sep}{query_str}"

        encoded_body: bytes | None = None
        if method.upper() == "POST" and form_data is not None:
            encoded_body = urllib.parse.urlencode(form_data, doseq=True).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/x-www-form-urlencoded")

        req = urllib.request.Request(
            full_url,
            data=encoded_body,
            headers=req_headers,
            method=method.upper(),
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return HttpResponsePayload(
                    url=resp.geturl(),
                    status_code=getattr(resp, "status", 200),
                    body=resp.read(),
                    content_type=resp.headers.get("Content-Type", ""),
                )
        except urllib.error.HTTPError as exc:
            body = exc.read() if exc.fp is not None else b""
            return HttpResponsePayload(
                url=full_url,
                status_code=exc.code,
                body=body,
                content_type=exc.headers.get("Content-Type", "") if exc.headers else "",
            )

    def fetch_json(
        self,
        endpoints: str | list[str],
        *,
        method: str = "GET",
        params: dict[str, Any] | None = None,
        form_data: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[dict[str, Any], bytes, str]:
        """
        Execute HTTP request across one or more mirror endpoints with retry/backoff.
        Returns (parsed_json_dict, raw_response_bytes, final_url).
        """
        urls = [endpoints] if isinstance(endpoints, str) else list(endpoints)
        if not urls:
            raise ValueError("At least one endpoint URL is required")

        last_exc: Exception | None = None
        total_attempts = max(self.max_retries, len(urls))

        for attempt in range(total_attempts):
            url = urls[attempt % len(urls)]
            try:
                payload = self._transport(
                    method=method,
                    url=url,
                    params=params,
                    form_data=form_data,
                    headers=headers,
                    timeout=self.timeout_seconds,
                )

                if payload.status_code in RETRYABLE_STATUS_CODES:
                    last_exc = CrawlError(
                        f"Retryable HTTP {payload.status_code} from {url}: "
                        f"{payload.body[:200].decode('utf-8', errors='replace')}"
                    )
                    logger.warning(
                        "Attempt %d/%d got HTTP %d from %s",
                        attempt + 1,
                        total_attempts,
                        payload.status_code,
                        url,
                    )
                elif payload.status_code >= 400:
                    raise CrawlError(
                        f"HTTP {payload.status_code} from {url}: "
                        f"{payload.body[:300].decode('utf-8', errors='replace')}"
                    )
                else:
                    try:
                        parsed = json.loads(payload.body.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                        err = NonJsonResponseError(
                            f"Non-JSON response from {url} (HTTP {payload.status_code}, "
                            f"content-type={payload.content_type!r}): {exc}",
                            raw_body=payload.body,
                            status_code=payload.status_code,
                            url=url,
                        )
                        last_exc = err
                        logger.warning("Attempt %d/%d non-JSON from %s", attempt + 1, total_attempts, url)
                    else:
                        if not isinstance(parsed, dict):
                            raise CrawlError(f"Expected JSON object from {url}, got {type(parsed).__name__}")
                        return parsed, payload.body, payload.url

            except NonJsonResponseError as exc:
                last_exc = exc
            except CrawlError:
                raise
            except Exception as exc:  # noqa: BLE001
                last_exc = CrawlError(f"Transport error calling {url}: {exc}")
                logger.warning("Attempt %d/%d transport error on %s: %s", attempt + 1, total_attempts, url, exc)

            if attempt < total_attempts - 1:
                delay = self.backoff_seconds[min(attempt, len(self.backoff_seconds) - 1)]
                self._sleep(delay)

        assert last_exc is not None
        raise last_exc


@dataclass
class RawBatchWriter:
    """
    Immutable Raw Storage batch writer following dataengineer-docs.md §5:
    <raw_storage_dir>/pipeline_2/<source_name>/<batch_id>/
      ├── original/<file>.json      (immutable raw API responses)
      ├── request_spec.*            (exact OverpassQL or query params)
      └── metadata.json             (batch_id, SHA-256 checksums, status, record_count)
    """

    raw_storage_dir: Path
    source_name: str
    source_type: str = "public_api"
    pipeline_id: str = "pipeline_2"
    batch_id: str = field(default="")
    ingestion_time: str = field(default_factory=utc_now_iso)
    files: dict[str, RawFileRecord] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.raw_storage_dir = Path(self.raw_storage_dir).resolve()
        if not self.batch_id:
            self.batch_id = generate_batch_id(self.source_name)
        self.batch_dir.mkdir(parents=True, exist_ok=True)
        self.original_dir.mkdir(parents=True, exist_ok=True)
        self._load_existing_original_records()

    @property
    def batch_dir(self) -> Path:
        return self.raw_storage_dir / self.pipeline_id / self.source_name / self.batch_id

    @property
    def original_dir(self) -> Path:
        return self.batch_dir / "original"

    @property
    def metadata_path(self) -> Path:
        return self.batch_dir / "metadata.json"

    def _load_existing_original_records(self) -> None:
        for existing in sorted(self.original_dir.glob("*")):
            if existing.is_file():
                rel = f"original/{existing.name}"
                fmt = existing.suffix.lstrip(".").lower() or "bin"
                self.files[rel] = RawFileRecord(
                    path=rel,
                    format=fmt,
                    size_bytes=existing.stat().st_size,
                    checksum_sha256=compute_sha256_file(existing),
                )

    def has_original(self, filename: str) -> bool:
        return (self.original_dir / filename).exists()

    def write_original(
        self,
        filename: str,
        content: bytes,
        *,
        fmt: str = "json",
        skip_if_exists: bool = False,
    ) -> RawFileRecord:
        target = self.original_dir / filename
        rel = f"original/{filename}"
        if target.exists():
            if skip_if_exists:
                rec = self.files.get(rel) or RawFileRecord(
                    path=rel,
                    format=fmt,
                    size_bytes=target.stat().st_size,
                    checksum_sha256=compute_sha256_file(target),
                )
                self.files[rel] = rec
                return rec
            raise FileExistsError(
                f"Immutable raw file already exists and cannot be overwritten: {target}"
            )

        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(content)
        tmp.replace(target)

        rec = RawFileRecord(
            path=rel,
            format=fmt,
            size_bytes=len(content),
            checksum_sha256=compute_sha256_bytes(content),
        )
        self.files[rel] = rec
        return rec

    def write_auxiliary(self, filename: str, content: str | bytes) -> Path:
        target = self.batch_dir / filename
        if isinstance(content, str):
            target.write_text(content, encoding="utf-8")
        else:
            target.write_bytes(content)
        return target

    def write_metadata(
        self,
        *,
        status: BatchStatus,
        record_count: int = 0,
        error_message: str | None = None,
        params: dict[str, Any] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "batch_id": self.batch_id,
            "pipeline_id": self.pipeline_id,
            "source_name": self.source_name,
            "source_type": self.source_type,
            "ingestion_time": self.ingestion_time,
            "updated_at": utc_now_iso(),
            "files": [rec.to_dict() for rec in self.files.values()],
            "record_count": int(record_count),
            "status": status,
            "error_message": error_message,
            "params": params or {},
        }
        if extra:
            payload.update(extra)
        self.metadata_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return payload

    def upload_to_minio(self, storage: Any) -> list[dict[str, Any]]:
        """Upload every file in this raw batch to MinIO under raw/external/<source>/<batch_id>/."""
        uploaded: list[dict[str, Any]] = []
        prefix = f"raw/external/{self.source_name}/{self.batch_id}"
        for path in sorted(self.batch_dir.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(self.batch_dir).as_posix()
            ctype = "application/json" if path.suffix.lower() == ".json" else "text/plain"
            info = storage.upload_file(path, f"{prefix}/{rel}", content_type=ctype)
            uploaded.append(info)
        return uploaded

    @staticmethod
    def list_batches(
        raw_storage_dir: str | Path,
        *,
        source_name: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        root = Path(raw_storage_dir).resolve() / "pipeline_2"
        if not root.exists():
            return []

        pattern = f"{source_name}/*/metadata.json" if source_name else "*/*/metadata.json"
        items: list[dict[str, Any]] = []
        for meta_file in root.glob(pattern):
            try:
                data = json.loads(meta_file.read_text(encoding="utf-8"))
                data["batch_dir"] = str(meta_file.parent)
                items.append(data)
            except Exception:  # noqa: BLE001
                continue

        items.sort(key=lambda x: str(x.get("ingestion_time", "")), reverse=True)
        return items[:limit]
