from __future__ import annotations

import ipaddress
import json
import socket
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
import polars as pl

from app.ingest.multi_reader import extract_records_from_json_obj, records_to_dataframe

MAX_API_RESPONSE_BYTES = 25 * 1024 * 1024  # 25 MB


def validate_public_http_url(url: str) -> str:
    """Validate URL scheme and block SSRF against loopback, private LAN, and link-local/metadata IPs."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http:// and https:// API URLs are permitted")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise ValueError("API URL is missing a valid hostname")

    if hostname in {"localhost", "ip6-localhost"} or hostname.endswith(
        (".local", ".internal", ".localhost")
    ):
        raise ValueError(f"Internal hostname '{hostname}' is not permitted")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        addr_infos = socket.getaddrinfo(hostname, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve hostname '{hostname}'") from exc

    if not addr_infos:
        raise ValueError(f"Hostname '{hostname}' resolved to no addresses")

    for info in addr_infos:
        ip_raw = str(info[4][0])
        ip_str = ip_raw.split("%", 1)[0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError as exc:
            raise ValueError(
                f"Target address '{ip_raw}' for '{hostname}' is invalid"
            ) from exc
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise ValueError(
                f"Target address '{ip_str}' for '{hostname}' is blocked by SSRF policy"
            )

    return url.strip()


async def fetch_json_api_to_parquet(
    *,
    url: str,
    method: Literal["GET", "POST"] = "GET",
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    records_path: str | None = None,
    parquet_path: Path,
) -> tuple[pl.DataFrame, int, int, dict[str, Any]]:
    safe_url = validate_public_http_url(url)
    req_headers = {"Accept": "application/json", **(headers or {})}

    chunks: list[bytes] = []
    total_bytes = 0

    async with (
        httpx.AsyncClient(timeout=15.0, follow_redirects=False) as client,
        client.stream(
            method.upper(),
            safe_url,
            headers=req_headers,
            json=json_body if method.upper() == "POST" and json_body else None,
        ) as resp,
    ):
        if resp.status_code >= 400:
            raise ValueError(f"Remote API returned HTTP {resp.status_code}")

        async for chunk in resp.aiter_bytes():
            total_bytes += len(chunk)
            if total_bytes > MAX_API_RESPONSE_BYTES:
                raise ValueError("Remote API response exceeds 25MB limit")
            chunks.append(chunk)

    raw_bytes = b"".join(chunks)
    if not raw_bytes:
        raise ValueError("Remote API returned an empty response")

    parsed = json.loads(raw_bytes.decode("utf-8", errors="replace"))
    records = extract_records_from_json_obj(parsed, records_path=records_path)
    df = records_to_dataframe(records)

    null_cols = [c for c in df.columns if df[c].dtype == pl.Null]
    if null_cols:
        df = df.with_columns([pl.col(c).cast(pl.Utf8) for c in null_cols])

    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(parquet_path, compression="zstd")
    parquet_size = parquet_path.stat().st_size

    return df, total_bytes, parquet_size, {"source_format": "api"}
