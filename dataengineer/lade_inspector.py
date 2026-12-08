from __future__ import annotations

import csv
import json
import lzma
import pickle
import sys
from pathlib import Path
from typing import Any

# Allow wide WKT geometry fields (e.g. LINESTRING in roads.csv)
csv.field_size_limit(min(sys.maxsize, 10 * 1024 * 1024))


def detect_delimiter(header_line: str) -> str:
    """Detect whether a delimited text file uses tab or comma."""
    tab_count = header_line.count("\t")
    comma_count = header_line.count(",")
    if tab_count > comma_count and tab_count > 0:
        return "\t"
    return ","


def count_lines_fast(path: Path, chunk_size: int = 4 * 1024 * 1024) -> int:
    """Count total lines using buffered binary reads without loading file into RAM."""
    count = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            count += chunk.count(b"\n")
    return count


def _infer_sample_dtype(values: list[str]) -> str:
    non_empty = [v.strip() for v in values if v is not None and v.strip() != ""]
    if not non_empty:
        return "empty"
    if all(v.startswith(("LINESTRING", "POLYGON", "POINT", "MULTI")) for v in non_empty):
        return "wkt_geometry"
    try:
        for v in non_empty:
            int(v)
        return "int"
    except ValueError:
        pass
    try:
        for v in non_empty:
            float(v)
        return "float"
    except ValueError:
        pass
    return "string"


def inspect_csv_file(
    path: str | Path,
    *,
    sample_rows: int = 5,
    count_rows: bool = False,
    max_cell_chars: int = 120,
) -> dict[str, Any]:
    """Stream-inspect a CSV/TSV file: header, delimiter, sample dtypes, and optional row count."""
    file_path = Path(path)
    size_bytes = file_path.stat().st_size

    with file_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        first_line = fh.readline()
        delimiter = detect_delimiter(first_line)
        fh.seek(0)
        reader = csv.reader(fh, delimiter=delimiter)
        columns = next(reader, [])
        samples: list[dict[str, str]] = []
        col_values: list[list[str]] = [[] for _ in columns]

        for _ in range(sample_rows):
            row = next(reader, None)
            if row is None:
                break
            row_dict: dict[str, str] = {}
            for idx, col in enumerate(columns):
                val = row[idx] if idx < len(row) else ""
                col_values[idx].append(val)
                row_dict[col] = (
                    val if len(val) <= max_cell_chars else f"{val[:max_cell_chars]}..."
                )
            samples.append(row_dict)

    inferred_dtypes = {
        col: _infer_sample_dtype(col_values[idx])
        for idx, col in enumerate(columns)
    }

    result: dict[str, Any] = {
        "path": str(file_path),
        "format": "tsv" if delimiter == "\t" else "csv",
        "delimiter": "\\t" if delimiter == "\t" else delimiter,
        "size_mb": round(size_bytes / (1024 * 1024), 2),
        "num_columns": len(columns),
        "columns": columns,
        "inferred_dtypes": inferred_dtypes,
        "sample_rows": samples,
    }
    if count_rows:
        total_lines = count_lines_fast(file_path)
        result["row_count"] = max(0, total_lines - 1)
    return result


def inspect_pkl_xz_file(
    path: str | Path,
    *,
    sample_rows: int = 5,
    allow_load: bool = False,
    max_compressed_mb: float = 50.0,
) -> dict[str, Any]:
    """Inspect a .pkl.xz file safely. Skips decompression by default for large files."""
    file_path = Path(path)
    size_mb = round(file_path.stat().st_size / (1024 * 1024), 2)
    base: dict[str, Any] = {
        "path": str(file_path),
        "format": "pkl.xz",
        "size_mb": size_mb,
    }

    if not allow_load or size_mb > max_compressed_mb:
        base["skipped_load"] = True
        base["reason"] = (
            "allow_load=False (metadata-only mode)"
            if not allow_load
            else f"size_mb ({size_mb}MB) > max_compressed_mb ({max_compressed_mb}MB)"
        )
        return base

    with lzma.open(file_path, "rb") as fh:
        obj = pickle.load(fh)  # noqa: S301

    base["skipped_load"] = False
    base["python_type"] = type(obj).__name__

    if hasattr(obj, "columns") and hasattr(obj, "shape"):
        base["shape"] = list(obj.shape)
        base["columns"] = [str(c) for c in obj.columns]
        if hasattr(obj, "dtypes"):
            base["dtypes"] = {str(k): str(v) for k, v in obj.dtypes.items()}
        if hasattr(obj, "head"):
            base["sample_rows"] = obj.head(sample_rows).to_dict(orient="records")
    return base


def inspect_file(
    path: str | Path,
    *,
    sample_rows: int = 3,
    count_rows: bool = False,
    allow_pkl_load: bool = False,
    max_pkl_mb: float = 50.0,
) -> dict[str, Any]:
    """Unified entry point to inspect any file inside dataengineer/LaDe safely."""
    file_path = Path(path)
    name_lower = file_path.name.lower()

    if name_lower.endswith((".csv", ".tsv")):
        return inspect_csv_file(
            file_path, sample_rows=sample_rows, count_rows=count_rows
        )
    if name_lower.endswith(".pkl.xz"):
        return inspect_pkl_xz_file(
            file_path,
            sample_rows=sample_rows,
            allow_load=allow_pkl_load,
            max_compressed_mb=max_pkl_mb,
        )

    size_mb = round(file_path.stat().st_size / (1024 * 1024), 3)
    return {
        "path": str(file_path),
        "format": file_path.suffix.lstrip(".") or "unknown",
        "size_mb": size_mb,
    }


def inspect_lade_directory(
    root_dir: str | Path = "dataengineer/LaDe",
    *,
    sample_rows: int = 2,
    count_rows: bool = False,
) -> dict[str, Any]:
    """Scan all files under dataengineer/LaDe without loading large files into RAM."""
    root = Path(root_dir)
    files: list[dict[str, Any]] = []
    by_format: dict[str, int] = {}
    total_size_mb = 0.0

    for item in sorted(root.rglob("*")):
        if not item.is_file() or item.name.startswith("."):
            continue
        info = inspect_file(item, sample_rows=sample_rows, count_rows=count_rows)
        files.append(info)
        fmt = str(info.get("format", "unknown"))
        by_format[fmt] = by_format.get(fmt, 0) + 1
        total_size_mb += float(info.get("size_mb", 0.0))

    return {
        "root": str(root),
        "total_files": len(files),
        "total_size_mb": round(total_size_mb, 2),
        "formats": by_format,
        "files": files,
    }


if __name__ == "__main__":
    summary = inspect_lade_directory("dataengineer/LaDe", sample_rows=1, count_rows=False)
    print(
        json.dumps(
            {
                "root": summary["root"],
                "total_files": summary["total_files"],
                "total_size_mb": summary["total_size_mb"],
                "formats": summary["formats"],
                "files": [
                    {
                        "path": f["path"],
                        "format": f["format"],
                        "size_mb": f["size_mb"],
                        "num_columns": f.get("num_columns"),
                        "columns": f.get("columns"),
                    }
                    for f in summary["files"]
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
