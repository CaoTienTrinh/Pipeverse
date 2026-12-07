"""Task 2.3 — Resilient HTTP API client with max-3 retries and env-var secret handling."""

from __future__ import annotations

import os
import time
from typing import Any

import requests

from dataengineer.common.logger import get_logger
from dataengineer.pipeline_2_external.error_handling import ExternalCollectionError


class ResilientAPIClient:
    """Executes GET/POST requests with retry backoff and environment-based API keys."""

    def __init__(
        self,
        *,
        timeout_seconds: int = 25,
        max_retries: int = 3,
        retry_backoff_seconds: float = 1.5,
        user_agent: str = "LaDe-DataEngineering-Pipeline/1.0",
        api_key_env: str | None = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self.user_agent = user_agent
        self.api_key = os.getenv(api_key_env, "") if api_key_env else ""
        self.logger = get_logger("pipeline_2.api_client")

    def request_bytes(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        data: str | bytes | dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> bytes:
        req_headers = {"User-Agent": self.user_agent}
        if headers:
            req_headers.update(headers)
        if self.api_key:
            req_headers["Authorization"] = f"Bearer {self.api_key}"

        last_err: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = requests.request(
                    method=method.upper(),
                    url=url,
                    params=params,
                    data=data,
                    headers=req_headers,
                    timeout=self.timeout_seconds,
                )
                if resp.status_code >= 500 or resp.status_code == 429:
                    raise ExternalCollectionError(f"HTTP {resp.status_code} from {url}")
                resp.raise_for_status()
                return resp.content
            except Exception as exc:
                last_err = exc
                self.logger.warning(
                    "API request attempt %d/%d failed for %s: %s",
                    attempt,
                    self.max_retries,
                    url,
                    exc,
                )
                if attempt < self.max_retries:
                    time.sleep(self.retry_backoff_seconds * attempt)

        raise ExternalCollectionError(
            f"Exhausted {self.max_retries} retries for {url}: {last_err}"
        ) from last_err
