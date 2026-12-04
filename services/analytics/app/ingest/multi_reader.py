from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import fastexcel
import polars as pl

_NUMERIC_CLEAN_RE = re.compile(r"^[+-]?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$")


def _flatten_record(record: dict[str, Any]) -> dict[str, Any]:
    flat: dict[str, Any] = {}
    for key, val in record.items():
        if isinstance(val, dict):
            for sub_k, sub_v in val.items():
                col_key = f"{key}_{sub_k}"
                if isinstance(sub_v, (dict, list)):
                    flat[col_key] = json.dumps(sub_v, ensure_ascii=False)
                else:
                    flat[col_key] = sub_v
        elif isinstance(val, list):
            flat[key] = json.dumps(val, ensure_ascii=False)
        else:
            flat[key] = val
    return flat


def extract_records_from_json_obj(
    obj: Any,
    records_path: str | None = None,
) -> list[dict[str, Any]]:
    target = obj
    if records_path and records_path.strip():
        for part in records_path.strip().split("."):
            if isinstance(target, dict) and part in target:
                target = target[part]
            else:
                raise ValueError(f"recordsPath '{records_path}' not found in JSON payload")

    if isinstance(target, list):
        dict_items = [x for x in target if isinstance(x, dict)]
        if dict_items:
            return [_flatten_record(r) for r in dict_items]
        raise ValueError("JSON array does not contain object records")

    if isinstance(target, dict):
        # Auto-discover first list of dicts at depth 1 or 2
        for v in target.values():
            if isinstance(v, list) and v and isinstance(v[0], dict):
                return [_flatten_record(r) for r in v if isinstance(r, dict)]
        for v in target.values():
            if isinstance(v, dict):
                for sub_v in v.values():
                    if isinstance(sub_v, list) and sub_v and isinstance(sub_v[0], dict):
                        return [_flatten_record(r) for r in sub_v if isinstance(r, dict)]
        return [_flatten_record(target)]

    raise ValueError("Unsupported JSON structure: expected array of objects or object wrapper")


def _promote_string_columns(df: pl.DataFrame) -> pl.DataFrame:
    """Promote string columns from JSON/Excel that cleanly represent numbers or ISO dates."""
    exprs: list[pl.Expr] = []
    for col_name in df.columns:
        s = df[col_name]
        if s.dtype == pl.Null:
            exprs.append(pl.col(col_name).cast(pl.Utf8))
            continue
        if s.dtype != pl.Utf8:
            continue

        non_null = s.drop_nulls().str.strip_chars()
        non_empty = non_null.filter(non_null != "")
        if non_empty.len() == 0:
            continue

        sample = non_empty.head(200).to_list()
        num_hits = sum(1 for v in sample if isinstance(v, str) and _NUMERIC_CLEAN_RE.match(v))
        if num_hits / len(sample) >= 0.95:
            cleaned = pl.col(col_name).str.strip_chars().str.replace_all(",", "")
            has_dot = any("." in v for v in sample if isinstance(v, str))
            target_dtype = pl.Float64 if has_dot else pl.Int64
            exprs.append(cleaned.cast(target_dtype, strict=False).alias(col_name))

    return df.with_columns(exprs) if exprs else df


def _sanitize_column_names(df: pl.DataFrame) -> pl.DataFrame:
    seen: dict[str, int] = {}
    rename_map: dict[str, str] = {}
    for idx, name in enumerate(df.columns):
        clean = str(name).strip() or f"column_{idx + 1}"
        if clean in seen:
            seen[clean] += 1
            clean = f"{clean}_{seen[clean]}"
        else:
            seen[clean] = 1
        if clean != name:
            rename_map[name] = clean
    return df.rename(rename_map) if rename_map else df


def records_to_dataframe(records: list[dict[str, Any]]) -> pl.DataFrame:
    if not records:
        raise ValueError("Dataset contains 0 records")
    df = pl.from_dicts(records, infer_schema_length=min(len(records), 10_000))
    df = _sanitize_column_names(df)
    return _promote_string_columns(df)


def _sniff_csv_separator(src_path: Path, default_sep: str = ",") -> str:
    try:
        with src_path.open("rb") as f:
            head = f.read(4096).decode("utf-8", errors="ignore")
        first_line = head.splitlines()[0] if head else ""
        candidates = [",", "\t", ";", "|"]
        counts = {sep: first_line.count(sep) for sep in candidates}
        best = max(counts, key=lambda k: counts[k])
        return best if counts[best] > 0 else default_sep
    except OSError:
        return default_sep


def ingest_file_to_parquet(
    src_path: Path,
    filename: str,
    parquet_path: Path,
    *,
    sheet_name: str | None = None,
    records_path: str | None = None,
) -> tuple[pl.DataFrame, int, dict[str, Any]]:
    ext = Path(filename.lower()).suffix
    meta: dict[str, Any] = {"source_format": ext.lstrip(".") or "csv"}

    if ext in (".csv", ".tsv", ""):
        sep = "\t" if ext == ".tsv" else _sniff_csv_separator(src_path, ",")
        df = pl.read_csv(
            src_path,
            separator=sep,
            infer_schema_length=10_000,
            try_parse_dates=True,
            ignore_errors=True,
            encoding="utf8-lossy",
        )
        df = _sanitize_column_names(df)
        df = _promote_string_columns(df)

    elif ext == ".xlsx":
        wb = fastexcel.read_excel(src_path)
        sheet_names = list(wb.sheet_names)
        if not sheet_names:
            raise ValueError("Excel workbook contains no sheets")

        chosen_sheet: str | None = None
        df: pl.DataFrame | None = None

        if sheet_name and sheet_name.strip():
            if sheet_name not in sheet_names:
                raise ValueError(
                    f"Sheet '{sheet_name}' not found. Available sheets: {', '.join(sheet_names)}"
                )
            chosen_sheet = sheet_name
            df = pl.read_excel(src_path, sheet_name=chosen_sheet, engine="calamine")
        else:
            for candidate in sheet_names:
                candidate_df = pl.read_excel(src_path, sheet_name=candidate, engine="calamine")
                if candidate_df.height > 0 and candidate_df.width > 0:
                    chosen_sheet = candidate
                    df = candidate_df
                    break
            if df is None:
                chosen_sheet = sheet_names[0]
                df = pl.read_excel(src_path, sheet_name=chosen_sheet, engine="calamine")

        meta["available_sheets"] = sheet_names
        meta["selected_sheet"] = chosen_sheet
        df = _sanitize_column_names(df)
        df = _promote_string_columns(df)

    elif ext in (".jsonl", ".ndjson"):
        records: list[dict[str, Any]] = []
        with src_path.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                stripped = line.strip()
                if not stripped:
                    continue
                parsed = json.loads(stripped)
                if isinstance(parsed, dict):
                    records.append(_flatten_record(parsed))
        df = records_to_dataframe(records)

    elif ext == ".json":
        raw_text = src_path.read_text(encoding="utf-8", errors="replace")
        parsed_json = json.loads(raw_text)
        records = extract_records_from_json_obj(parsed_json, records_path=records_path)
        df = records_to_dataframe(records)

    elif ext == ".parquet":
        df = pl.read_parquet(src_path)
        df = _sanitize_column_names(df)

    else:
        raise ValueError(
            f"Unsupported file extension '{ext}'. Supported: .csv, .tsv, .xlsx, .json, .jsonl, .parquet"
        )

    if df.width == 0:
        raise ValueError("Dataset has 0 columns")

    # Ensure Null-typed columns are cast to Utf8 before Parquet write
    null_cols = [c for c in df.columns if df[c].dtype == pl.Null]
    if null_cols:
        df = df.with_columns([pl.col(c).cast(pl.Utf8) for c in null_cols])

    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(parquet_path, compression="zstd")
    return df, parquet_path.stat().st_size, meta
