from __future__ import annotations

import argparse
import csv
import gc
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

from gate_b_common import (
    DEFAULT_DATA_DIR,
    DEFAULT_MANIFEST_DIR,
    EXPECTED_FILES,
    compute_sha256_streaming,
)


def inspect_csv_counts(file_path: Path) -> Tuple[int, int]:
    with file_path.open("rb") as f:
        header = f.readline()
        if not header:
            return 0, 0
        sep = b"\t" if b"\t" in header else b","
        col_count = len(header.rstrip(b"\r\n").split(sep))
        row_count = sum(1 for line in f if line.strip())
    return row_count, col_count


def inspect_pkl_xz_counts(file_path: Path) -> Tuple[int, int]:
    df = pd.read_pickle(file_path, compression="xz")
    rows, cols = int(df.shape[0]), int(df.shape[1])
    del df
    gc.collect()
    return rows, cols


def inspect_zip_csv_counts(file_path: Path) -> Tuple[int, int]:
    row_count = 0
    col_count = 0
    with zipfile.ZipFile(file_path, "r") as zf:
        csv_members = [m for m in zf.namelist() if m.endswith(".csv")]
        for member in csv_members:
            with zf.open(member, "r") as raw_f:
                header = raw_f.readline()
                if header and col_count == 0:
                    sep = b"\t" if b"\t" in header else b","
                    col_count = len(header.rstrip(b"\r\n").split(sep))
                row_count += sum(1 for line in raw_f if line.strip())
    return row_count, col_count


def run_manifest(
    data_dir: Path = DEFAULT_DATA_DIR,
    manifest_dir: Path = DEFAULT_MANIFEST_DIR,
    skip_pkl_shape: bool = False,
) -> None:
    manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest_csv_path = manifest_dir / "manifest.csv"
    sha256_path = manifest_dir / "raw.sha256"

    rows: List[Dict[str, object]] = []
    sha_lines: List[str] = []
    audited_ts = datetime.now(timezone.utc).isoformat()

    for meta in EXPECTED_FILES:
        rel_path = meta["rel_path"]
        full_path = data_dir / rel_path
        if not full_path.exists():
            print(f"[MISSING] {rel_path}")
            rows.append({
                "rel_path": rel_path,
                "group": meta["group"],
                "role": meta["role"],
                "city_hint": meta["city_hint"],
                "exists": False,
                "size_bytes": 0,
                "size_mb": 0.0,
                "row_count": -1,
                "col_count": -1,
                "sha256": "MISSING",
                "audited_at_utc": audited_ts,
            })
            continue

        size_bytes = full_path.stat().st_size
        size_mb = round(size_bytes / (1024**2), 2)
        print(f"[HASHING] {rel_path} ({size_mb:.2f} MB)...")
        digest = compute_sha256_streaming(full_path)
        sha_lines.append(f"{digest}  {rel_path}")

        if rel_path.endswith(".csv"):
            row_count, col_count = inspect_csv_counts(full_path)
        elif rel_path.endswith(".pkl.xz"):
            row_count, col_count = (-1, -1) if skip_pkl_shape else inspect_pkl_xz_counts(full_path)
        elif rel_path.endswith(".zip"):
            row_count, col_count = inspect_zip_csv_counts(full_path)
        else:
            row_count, col_count = -1, -1

        rows.append({
            "rel_path": rel_path,
            "group": meta["group"],
            "role": meta["role"],
            "city_hint": meta["city_hint"],
            "exists": True,
            "size_bytes": size_bytes,
            "size_mb": size_mb,
            "row_count": row_count,
            "col_count": col_count,
            "sha256": digest,
            "audited_at_utc": audited_ts,
        })
        print(f"  -> rows={row_count:,}, cols={col_count}, sha256={digest[:16]}...")

    with manifest_csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    sha256_path.write_text("\n".join(sha_lines) + "\n", encoding="utf-8")
    print(f"[DONE B1] Saved {manifest_csv_path} and {sha256_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Gate B1: Read-only file manifest & SHA256 generator.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--manifest-dir", type=Path, default=DEFAULT_MANIFEST_DIR)
    parser.add_argument("--skip-pkl-shape", action="store_true", help="Skip loading .pkl.xz to count rows if RAM is tight")
    args = parser.parse_args()
    run_manifest(args.data_dir, args.manifest_dir, args.skip_pkl_shape)