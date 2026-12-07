# Mục đích: Tiếp nhận dữ liệu mở bên ngoài (Pipeline 2 — External Data Ingestion).

from .error_handling import ExternalCollectionError, record_collection_error
from .parsers import parse_csv_bytes, parse_html_table_or_links, parse_json_bytes, parse_parquet_bytes

__all__ = [
    "ExternalCollectionError",
    "parse_csv_bytes",
    "parse_html_table_or_links",
    "parse_json_bytes",
    "parse_parquet_bytes",
    "record_collection_error",
]
