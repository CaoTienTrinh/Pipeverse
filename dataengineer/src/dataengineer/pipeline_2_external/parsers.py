# Mục đích: Task 2.4 — Giải mã dữ liệu thô từ nhiều định dạng (JSON, CSV, Parquet, HTML — AC-03).

from __future__ import annotations

import io
import json
from typing import Any

from bs4 import BeautifulSoup
import pandas as pd


def parse_json_bytes(raw_bytes: bytes) -> dict[str, Any] | list[Any]:
    # Đọc phản hồi JSON từ các API công khai (OpenStreetMap Overpass, Open-Meteo)
    return json.loads(raw_bytes.decode("utf-8"))


def parse_csv_bytes(raw_bytes: bytes, delimiter: str = ",") -> pd.DataFrame:
    # Đọc nội dung file CSV/TSV từ vùng nhớ byte
    return pd.read_csv(io.BytesIO(raw_bytes), sep=delimiter)


def parse_parquet_bytes(raw_bytes: bytes) -> pd.DataFrame:
    # Đọc nội dung file Parquet từ vùng nhớ byte
    return pd.read_parquet(io.BytesIO(raw_bytes))


def parse_html_table_or_links(raw_bytes: bytes) -> list[dict[str, str]]:
    # Trích xuất bảng HTML (<table>) hoặc danh sách liên kết từ trang web công khai
    soup = BeautifulSoup(raw_bytes.decode("utf-8", errors="replace"), "lxml")
    records: list[dict[str, str]] = []

    for tbl in soup.find_all("table"):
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
