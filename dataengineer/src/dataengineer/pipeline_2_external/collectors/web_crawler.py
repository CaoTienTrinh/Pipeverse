"""Polite Web Crawler obeying robots.txt and rate limits (Task 2.3)."""

from __future__ import annotations

import time
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from dataengineer.pipeline_2_external.collectors.api_client import ResilientAPIClient
from dataengineer.pipeline_2_external.error_handling import ExternalCollectionError
from dataengineer.pipeline_2_external.parsers import parse_html_table_or_links


class PoliteWebCrawler:
    """Fetches public HTML pages after checking robots.txt compliance."""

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
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots_cache:
            rp = RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            try:
                raw = self.client.request_bytes("GET", robots_url)
                rp.parse(raw.decode("utf-8", errors="replace").splitlines())
            except Exception:
                # Standard robots convention: if robots.txt doesn't exist (404), crawling is allowed
                rp.parse([])
            self._robots_cache[origin] = rp
        return self._robots_cache[origin].can_fetch(self.user_agent, url)

    def fetch_and_parse(self, url: str, *, respect_robots: bool = True) -> tuple[bytes, list[dict[str, str]]]:
        if respect_robots and not self.is_allowed(url):
            raise ExternalCollectionError(f"Crawling disallowed by robots.txt for URL: {url}")
        time.sleep(self.rate_limit_seconds)
        raw_html = self.client.request_bytes("GET", url)
        records = parse_html_table_or_links(raw_html)
        return raw_html, records
