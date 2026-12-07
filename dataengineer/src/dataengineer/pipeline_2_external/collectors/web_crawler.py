# Mục đích: Thu thập dữ liệu từ trang web công khai, tự động kiểm tra `robots.txt` và giới hạn tần suất gọi.

from __future__ import annotations

import time
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from dataengineer.pipeline_2_external.collectors.api_client import ResilientAPIClient
from dataengineer.pipeline_2_external.error_handling import ExternalCollectionError
from dataengineer.pipeline_2_external.parsers import parse_html_table_or_links


class PoliteWebCrawler:
    # Bộ cào web tuân thủ quy tắc robots.txt và thời gian nghỉ giữa các request

    def __init__(
        self,
        *,
        user_agent: str = "LaDe-DataEngineering-Pipeline/1.0",
        rate_limit_seconds: float = 1.0,
        max_retries: int = 3,
    ) -> None:
        self.user_agent = user_agent
        self.rate_limit_seconds = rate_limit_seconds
        self.client = ResilientAPIClient(max_retries=max_retries, user_agent=user_agent)
        self._robots_cache: dict[str, RobotFileParser] = {}

    def is_allowed(self, url: str) -> bool:
        # Tải và kiểm tra quyền truy cập URL trong file /robots.txt của tên miền đích
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots_cache:
            rp = RobotFileParser()
            try:
                raw = self.client.request_bytes("GET", f"{origin}/robots.txt")
                rp.parse(raw.decode("utf-8", errors="replace").splitlines())
            except Exception:
                # Theo chuẩn web: nếu trang không có file robots.txt thì mặc định cho phép đọc công khai
                rp.parse([])
            self._robots_cache[origin] = rp
        return self._robots_cache[origin].can_fetch(self.user_agent, url)

    def fetch_and_parse(self, url: str, *, respect_robots: bool = True) -> tuple[bytes, list[dict[str, str]]]:
        # Nghỉ đúng tần suất cấu hình, tải HTML gốc và bóc tách các dòng dữ liệu
        if respect_robots and not self.is_allowed(url):
            raise ExternalCollectionError(f"URL bị chặn bởi robots.txt: {url}")
        time.sleep(self.rate_limit_seconds)
        raw_html = self.client.request_bytes("GET", url)
        return raw_html, parse_html_table_or_links(raw_html)
