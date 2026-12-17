from __future__ import annotations

import pickle
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import polars as pl
import pyarrow.parquet as pq
from pydantic import BaseModel, Field

from src.extractors.file_detector import (
    CanonicalFileType,
    CompressionType,
    compute_sha256_prefix,
    detect_canonical_file_type,
    normalize_file_identity,
)

NormalizedDtype = Literal["int64", "float64", "string", "boolean", "datetime", "date"]

_MD5_RE = re.compile(r"^[0-9a-fA-F]{32}$")
_MMDD_TIME_RE = re.compile(r"^\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}$")
_MMDD_DATE_RE = re.compile(r"^\d{3,4}$")


class FileMetadataModel(BaseModel):
    original_name: str
    normalized_name: str
    normalized_filename: str
    compression: CompressionType
    canonical_file_type: CanonicalFileType
    delimiter: str | None = None
    original_size_bytes: int
    decompressed_size_bytes: int
    row_count_sample: int
    col_count: int
    sha256_prefix: str


class ExtractedColumnSchema(BaseModel):
    name: str
    raw_dtype: str
    normalized_dtype: NormalizedDtype
    logical_type: str
    nullable: bool
    null_count_sample: int
    sample_values: list[str] = Field(default_factory=list)


class ExtractedSchema(BaseModel):
    schema_version: str = "1.0"
    file_metadata: FileMetadataModel
    columns: list[ExtractedColumnSchema]


def map_polars_dtype_to_normalized(dtype: pl.DataType) -> NormalizedDtype:
    if dtype == pl.Boolean:
        return "boolean"
    if dtype.is_integer():
        return "int64"
    if dtype.is_float() or dtype == pl.Decimal:
        return "float64"
    if dtype == pl.Date:
        return "date"
    if dtype == pl.Datetime:
        return "datetime"
    return "string"


def infer_logical_type(
    col_name: str,
    norm_dtype: NormalizedDtype,
    non_null_samples: list[Any],
) -> str:
    lower = col_name.lower().strip()
    str_samples = [str(v).strip() for v in non_null_samples if str(v).strip() != ""]

    if not str_samples:
        return "empty"

    if any(
        s.startswith(("LINESTRING", "POLYGON", "POINT", "MULTILINESTRING", "MULTIPOLYGON"))
        for s in str_samples[:5]
    ):
        return "wkt_geometry"

    if norm_dtype == "string" and all(_MD5_RE.match(s) for s in str_samples[:10]):
        return "id_hash_md5"

    if norm_dtype == "string" and all(_MMDD_TIME_RE.match(s) for s in str_samples[:10]):
        return "timestamp_mmdd"

    if lower == "ds" and all(_MMDD_DATE_RE.match(s) for s in str_samples[:10]):
        return "date_mmdd"

    if "lat" in lower and norm_dtype in ("float64", "int64"):
        vals = [float(v) for v in non_null_samples[:20]]
        if all(-90.0 <= v <= 90.0 for v in vals):
            return "geo_wgs84_lat"
        return "geo_projected"

    if ("lng" in lower or "lon" in lower) and norm_dtype in ("float64", "int64"):
        vals = [float(v) for v in non_null_samples[:20]]
        if all(-180.0 <= v <= 180.0 for v in vals):
            return "geo_wgs84_lng"
        return "geo_projected"

    if (lower.endswith("_id") or lower == "id") and norm_dtype == "int64":
        return "id_int"

    if norm_dtype in ("int64", "float64"):
        return "numeric"
    if norm_dtype == "boolean":
        return "boolean"
    if norm_dtype in ("datetime", "date"):
        return norm_dtype

    unique_ratio = len(set(str_samples)) / max(1, len(str_samples))
    if unique_ratio <= 0.35 and len(str_samples) >= 5:
        return "categorical"
    return "text"


def _build_columns_from_polars_df(df: pl.DataFrame) -> list[ExtractedColumnSchema]:
    cols: list[ExtractedColumnSchema] = []
    for col_name in df.columns:
        s = df[col_name]
        norm_dtype = map_polars_dtype_to_normalized(s.dtype)
        null_cnt = int(s.null_count())
        non_null = s.drop_nulls().head(20).to_list()
        logical = infer_logical_type(col_name, norm_dtype, non_null)
        samples = [
            (str(v)[:100] + "...") if len(str(v)) > 100 else str(v)
            for v in non_null[:3]
        ]
        cols.append(
            ExtractedColumnSchema(
                name=col_name.strip(),
                raw_dtype=str(s.dtype),
                normalized_dtype=norm_dtype,
                logical_type=logical,
                nullable=null_cnt > 0 or df.height == 0,
                null_count_sample=null_cnt,
                sample_values=samples,
            )
        )
    return cols


class BaseSchemaExtractor(ABC):
    @abstractmethod
    def extract_sample_df(
        self,
        path: Path,
        *,
        delimiter: str | None = None,
        sample_rows: int = 2000,
    ) -> pl.DataFrame:
        ...


class CsvTsvSchemaExtractor(BaseSchemaExtractor):
    def extract_sample_df(
        self,
        path: Path,
        *,
        delimiter: str | None = None,
        sample_rows: int = 2000,
    ) -> pl.DataFrame:
        sep = delimiter or ","
        return (
            pl.scan_csv(
                path,
                separator=sep,
                ignore_errors=True,
                infer_schema_length=sample_rows,
            )
            .head(sample_rows)
            .collect()
        )


class ParquetSchemaExtractor(BaseSchemaExtractor):
    def extract_sample_df(
        self,
        path: Path,
        *,
        delimiter: str | None = None,
        sample_rows: int = 2000,
    ) -> pl.DataFrame:
        # Validate parquet footer fast via pyarrow, then read bounded sample
        _ = pq.read_metadata(path)
        return pl.scan_parquet(path).head(sample_rows).collect()


class JsonSchemaExtractor(BaseSchemaExtractor):
    def __init__(self, *, lines: bool) -> None:
        self._lines = lines

    def extract_sample_df(
        self,
        path: Path,
        *,
        delimiter: str | None = None,
        sample_rows: int = 2000,
    ) -> pl.DataFrame:
        if self._lines:
            return pl.scan_ndjson(path, infer_schema_length=sample_rows).head(sample_rows).collect()
        return pl.read_json(path).head(sample_rows)


class PickleDataFrameSchemaExtractor(BaseSchemaExtractor):
    def extract_sample_df(
        self,
        path: Path,
        *,
        delimiter: str | None = None,
        sample_rows: int = 2000,
    ) -> pl.DataFrame:
        with path.open("rb") as fh:
            obj = pickle.load(fh)  # noqa: S301
        if isinstance(obj, pl.DataFrame):
            return obj.head(sample_rows)
        if isinstance(obj, pd.DataFrame):
            sample_pd = obj.head(sample_rows).reset_index(drop=True)
            # Coerce mixed object columns safely to string before Arrow/Polars conversion
            for c in sample_pd.columns:
                if sample_pd[c].dtype == "object":
                    sample_pd[c] = sample_pd[c].astype("string")
            return pl.from_pandas(sample_pd)
        raise ValueError(
            f"Unsupported pickled object type '{type(obj).__name__}'; expected pandas/polars DataFrame"
        )


SCHEMA_EXTRACTOR_REGISTRY: dict[CanonicalFileType, BaseSchemaExtractor] = {
    "csv": CsvTsvSchemaExtractor(),
    "tsv": CsvTsvSchemaExtractor(),
    "parquet": ParquetSchemaExtractor(),
    "json": JsonSchemaExtractor(lines=False),
    "jsonl": JsonSchemaExtractor(lines=True),
    "pickle_df": PickleDataFrameSchemaExtractor(),
}


def extract_schema_for_file(
    decompressed_path: str | Path,
    *,
    original_name: str,
    compression: CompressionType = "none",
    original_size_bytes: int | None = None,
    sample_rows: int = 2000,
) -> ExtractedSchema:
    """
    Dispatch to the type-specific Schema Extractor and return a unified ExtractedSchema contract.
    """
    path = Path(decompressed_path).resolve()
    decompressed_size = path.stat().st_size
    canonical_type, delimiter = detect_canonical_file_type(path)
    identity = normalize_file_identity(original_name, canonical_type)

    extractor = SCHEMA_EXTRACTOR_REGISTRY[canonical_type]
    sample_df = extractor.extract_sample_df(
        path, delimiter=delimiter, sample_rows=sample_rows
    )
    columns = _build_columns_from_polars_df(sample_df)

    meta = FileMetadataModel(
        original_name=original_name,
        normalized_name=identity["normalized_name"],
        normalized_filename=identity["normalized_filename"],
        compression=compression,
        canonical_file_type=canonical_type,
        delimiter="\\t" if delimiter == "\t" else delimiter,
        original_size_bytes=original_size_bytes if original_size_bytes is not None else decompressed_size,
        decompressed_size_bytes=decompressed_size,
        row_count_sample=sample_df.height,
        col_count=len(columns),
        sha256_prefix=compute_sha256_prefix(path),
    )
    return ExtractedSchema(file_metadata=meta, columns=columns)
