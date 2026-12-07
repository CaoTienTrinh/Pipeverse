# Mục đích: Gọi HTTP API có cơ chế tự thử lại tối đa 3 lần khi timeout/lỗi mạng và lấy API key từ biến môi trường.

from __future__ import annotations

import os
import time
from typing import Any

import requests

from dataengineer.common.logger import get_logger
from dataengineer.pipeline_2_external.error_handling import ExternalCollectionError


class ResilientAPIClient:
    # Bộ gọi HTTP dùng chung cho cả OpenStreetMap Overpass API và Open-Meteo API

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
        # Không bao giờ ghi cứng API key trong code; chỉ đọc từ biến môi trường nếu có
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
                # Thử lại nếu máy chủ quá tải (429) hoặc lỗi phía server (5xx)
                if resp.status_code >= 500 or resp.status_code == 429:
                    raise ExternalCollectionError(f"HTTP {resp.status_code} từ {url}")
                resp.raise_for_status()
                return resp.content
            except Exception as exc:
                last_err = exc
                self.logger.warning(
                    "Lần gọi API %d/%d thất bại (%s): %s",
                    attempt,
                    self.max_retries,
                    url,
                    exc,
                )
                if attempt < self.max_retries:
                    time.sleep(self.retry_backoff_seconds * attempt)

        raise ExternalCollectionError(
            f"Đã thử lại hết {self.max_retries} lần nhưng vẫn lỗi tại {url}: {last_err}"
        ) from last_err
