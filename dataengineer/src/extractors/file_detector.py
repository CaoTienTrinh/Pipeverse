from __future__ import annotations

import hashlib
import re
import tarfile
from pathlib import Path
from typing import Literal

CompressionType = Literal["none", "gzip", "xz", "zip", "tar_gz"]
CanonicalFileType = Literal["csv", "tsv", "parquet", "json", "jsonl", "pickle_df"]

_CANONICAL_EXT: dict[CanonicalFileType, str] = {
    "csv": ".csv",
    "tsv": ".tsv",
    "parquet": ".parquet",
    "json": ".json",
    "jsonl": ".jsonl",
    "pickle_df": ".pkl",
}

_STRIP_SUFFIXES = (".tar.gz", ".tgz", ".pkl.xz", ".gz", ".xz", ".zip")


def compute_sha256_prefix(path: Path, sample_bytes: int = 1024 * 1024) -> str:
    """Compute a fast SHA-256 prefix over the first 1MB + file size for lightweight fingerprinting."""
    h = hashlib.sha256()
    size = path.stat().st_size
    h.update(str(size).encode("utf-8"))
    with path.open("rb") as fh:
        h.update(fh.read(sample_bytes))
    return h.hexdigest()[:16]


def detect_compression(path: str | Path) -> CompressionType:
    """Detect compression format using magic bytes (not trusting filename extension blindly)."""
    file_path = Path(path)
    with file_path.open("rb") as fh:
        magic = fh.read(8)

    if magic.startswith(b"\xfd7zXZ\x00"):
        return "xz"
    if magic.startswith(b"PK\x03\x04") or magic.startswith(b"PK\x05\x06"):
        return "zip"
    if magic.startswith(b"\x1f\x8b"):
        # Distinguish .tar.gz from plain .gz
        if file_path.name.lower().endswith((".tar.gz", ".tgz")) or tarfile.is_tarfile(file_path):
            return "tar_gz"
        return "gzip"
    return "none"


def detect_canonical_file_type(path: str | Path) -> tuple[CanonicalFileType, str | None]:
    """
    Detect true data file type after decompression using magic bytes & header sniffing.
    Returns (canonical_file_type, delimiter_or_none).
    """
    file_path = Path(path)
    with file_path.open("rb") as fh:
        head_bytes = fh.read(4096)

    if head_bytes.startswith(b"PAR1"):
        return "parquet", None

    # Python pickle protocol 2..5 starts with \x80\x02 .. \x80\x05
    if len(head_bytes) >= 2 and head_bytes[0] == 0x80 and head_bytes[1] in (2, 3, 4, 5):
        return "pickle_df", None

    lower_name = file_path.name.lower()
    if lower_name.endswith((".pkl", ".pickle")):
        return "pickle_df", None

    text = head_bytes.decode("utf-8", errors="replace").lstrip()
    if text.startswith("["):
        return "json", None
    if text.startswith("{"):
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        if len(lines) >= 2 and all(ln.startswith("{") for ln in lines[:2]):
            return "jsonl", None
        if lower_name.endswith((".jsonl", ".ndjson")):
            return "jsonl", None
        return "json", None

    # Delimited text: inspect first non-empty line for tab vs comma
    first_line = ""
    for ln in text.splitlines():
        if ln.strip():
            first_line = ln
            break

    tab_count = first_line.count("\t")
    comma_count = first_line.count(",")
    if tab_count > comma_count and tab_count > 0:
        return "tsv", "\t"
    return "csv", ","


def normalize_file_identity(
    original_name: str,
    canonical_file_type: CanonicalFileType,
) -> dict[str, str]:
    """Normalize filename and table name into safe snake_case with canonical extension."""
    base = Path(original_name).name
    lower = base.lower()
    stripped = base
    for suf in _STRIP_SUFFIXES:
        if lower.endswith(suf):
            stripped = base[: -len(suf)]
            break

    stem = Path(stripped).stem if "." in stripped else stripped
    normalized_name = re.sub(r"[^a-zA-Z0-9]+", "_", stem).strip("_").lower()
    if not normalized_name:
        normalized_name = "dataset"
    if normalized_name[0].isdigit():
        normalized_name = f"tbl_{normalized_name}"

    canonical_ext = _CANONICAL_EXT[canonical_file_type]
    return {
        "normalized_name": normalized_name,
        "canonical_extension": canonical_ext,
        "normalized_filename": f"{normalized_name}{canonical_ext}",
    }
