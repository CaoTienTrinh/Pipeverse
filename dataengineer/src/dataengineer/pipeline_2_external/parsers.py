"""Task 2.4 — Multi-format raw data parsers (JSON, HTML, CSV, Parquet — AC-03)."""

from __future__ import annotations

import io
import json
from typing import Any

from bs4 import BeautifulSoup
import pandas as pd


def parse_json_bytes(raw_bytes: bytes) -> dict[str, Any] | list[Any]:
    return json.loads(raw_bytes.decode("utf-8"))


def parse_csv_bytes(raw_bytes: bytes, delimiter: str = ",") -> pd.DataFrame:
    return pd.read_csv(io.BytesIO(raw_bytes), sep=delimiter)


def parse_parquet_bytes(raw_bytes: bytes) -> pd.DataFrame:
    return pd.read_parquet(io.BytesIO(raw_bytes))


def parse_html_table_or_links(raw_bytes: bytes) -> list[dict[str, str]]:
    soup = BeautifulSoup(raw_bytes.decode("utf-8", errors="replace"), "lxml")
    records: list[dict[str, str]] = []

    tables = soup.find_all("table")
    if tables:
        for tbl in tables:
            headers = [th.get_text(strip=True) for th in tbl.find_all("th")]
            for tr in tbl.find_all("tr"):
                cells = [td.get_text(strip=True) for td in tr.find_all("td")]
                if not cells:
                    continue
                if headers and len(headers) == len(cells):
                    records.append(dict(zip(headers, cells)))
                else:
                    records.append({f"col_{i}": val for i, val in enumerate(cells)})
        if records:
            return records

    for a_tag in soup.find_all("a", href=True):
        text = a_tag.get_text(strip=True)
        if text:
            records.append({"title": text, "href": str(a_tag["href"])})
    return records
