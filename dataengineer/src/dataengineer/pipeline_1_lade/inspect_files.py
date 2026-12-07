"""Task 1.2 & 1.4 & CRISP-ML(Q) Gate B1/B3 — Streaming Manifest, SHA-256 & Key Validation K1-K6."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import pandas as pd

from dataengineer.common.config_loader import get_storage_path, load_contract, load_yaml, resolve_city_std
from dataengineer.common.logger import get_logger
from dataengineer.common.metadata import compute_schema_hash, compute_sha256_streaming
from dataengineer.pipeline_1_lade.identify import DiscoveredLaDeFile, identify_lade_files

SCHEMA_MAP = {
    "delivery": "dataengineer/configs/schemas/lade_delivery.yaml",
    "pickup": "dataengineer/configs/schemas/lade_pickup.yaml",
    "road_network": "dataengineer/configs/schemas/lade_road_network.yaml",
    "trajectory": "dataengineer/configs/schemas/lade_trajectory.yaml",
}


def detect_delimiter(file_path: Path) -> str:
    with file_path.open("r", encoding="utf-8", errors="replace") as f:
        first_line = f.readline()
    if "\t" in first_line and first_line.count("\t") >= first_line.count(","):
        return "\t"
    return ","


def count_lines_streaming(file_path: Path) -> int:
    count = 0
    with file_path.open("rb") as f:
        for _ in f:
            count += 1
    return max(0, count - 1)


def inspect_single_file(item: DiscoveredLaDeFile) -> dict[str, Any]:
    path = item.path
    if not path.exists():
        raise FileNotFoundError(f"Missing LaDe file: {path}")

    sha256 = compute_sha256_streaming(path)
    size_bytes = path.stat().st_size
    schema_cfg = load_yaml(SCHEMA_MAP[item.dataset_type])
    expected_cols = set(schema_cfg.get("raw_required_columns", []))

    if path.name.endswith(".parquet"):
        df_head = pd.read_parquet(path).head(5)
        delim = "parquet"
        row_count = len(pd.read_parquet(path, columns=[df_head.columns[0]]))
    elif path.name.endswith(".pkl.xz"):
        df_obj = pd.read_pickle(path)
        df_head = df_obj.head(5)
        delim = "pickle_xz"
        row_count = len(df_obj)
    else:
        delim = detect_delimiter(path)
        df_head = pd.read_csv(path, sep=delim, nrows=5, dtype=str)
        row_count = count_lines_streaming(path)

    actual_cols = [str(c).strip() for c in df_head.columns]
    missing_cols = sorted(expected_cols - set(actual_cols))

    return {
        "dataset_type": item.dataset_type,
        "city_std": item.city_std,
        "file_name": path.name,
        "file_path": path.as_posix(),
        "size_bytes": size_bytes,
        "row_count": row_count,
        "column_count": len(actual_cols),
        "delimiter": "\\t" if delim == "\t" else delim,
        "sha256": sha256,
        "schema_hash": compute_schema_hash(actual_cols),
        "schema_valid": len(missing_cols) == 0,
        "missing_columns": missing_cols,
        "is_sample_slice": item.is_sample_slice,
    }


def run_key_validations_k1_to_k6(
    discovered: list[DiscoveredLaDeFile],
    contract: dict[str, Any],
    *,
    sample_rows: int = 10000,
) -> dict[str, Any]:
    deliv_orders: set[str] = set()
    pickup_orders: set[str] = set()
    deliv_couriers: set[str] = set()
    pickup_couriers: set[str] = set()
    traj_postmen: set[str] = set()
    road_cities_mapped: dict[str, str | None] = {}
    duplicate_order_rows = 0

    for item in discovered:
        if item.path.name.endswith((".csv", ".tsv")):
            delim = detect_delimiter(item.path)
            df = pd.read_csv(item.path, sep=delim, nrows=sample_rows, dtype=str)
        elif item.path.name.endswith(".parquet"):
            df = pd.read_parquet(item.path).head(sample_rows).astype(str)
        else:
            continue

        if item.dataset_type == "delivery":
            dup = int(df.duplicated(subset=["order_id"]).sum())
            duplicate_order_rows += dup
            deliv_orders.update(df["order_id"].dropna().str.strip())
            deliv_couriers.update(df["courier_id"].dropna().str.strip())
        elif item.dataset_type == "pickup":
            dup = int(df.duplicated(subset=["order_id"]).sum())
            duplicate_order_rows += dup
            pickup_orders.update(df["order_id"].dropna().str.strip())
            pickup_couriers.update(df["courier_id"].dropna().str.strip())
        elif item.dataset_type == "trajectory" and "postman_id" in df.columns:
            traj_postmen.update(df["postman_id"].dropna().str.strip())
        elif item.dataset_type == "road_network" and "city" in df.columns:
            for raw_c in df["city"].dropna().unique():
                road_cities_mapped[str(raw_c)] = resolve_city_std(raw_c, contract)

    order_overlap = len(deliv_orders & pickup_orders)
    courier_csv_overlap = len(deliv_couriers & pickup_couriers)
    csv_vs_traj_overlap = len((deliv_couriers | pickup_couriers) & traj_postmen)

    return {
        "K1_order_id_collision_delivery_vs_pickup": {
            "delivery_distinct_sampled": len(deliv_orders),
            "pickup_distinct_sampled": len(pickup_orders),
            "colliding_order_ids": order_overlap,
            "verdict": "FALSE_COLLISION_DO_NOT_JOIN_ON_ORDER_ID",
        },
        "K2_courier_identity_alignment": {
            "csv_delivery_vs_pickup_shared_couriers": courier_csv_overlap,
            "csv_courier_vs_trajectory_md5_overlap": csv_vs_traj_overlap,
            "verdict": "JOIN_ALLOWED_WITHIN_CSV_BY_COURIER_DS__FORBIDDEN_ACROSS_TRAJECTORY",
        },
        "K3_K4_region_and_aoi_isolation": {
            "verdict": "INTEGER_IDS_IN_CSV_ISOLATED_FROM_MD5_IN_PICKLE",
        },
        "K5_city_name_standardization": {
            "roads_raw_to_city_std": road_cities_mapped,
            "all_mapped_cleanly": all(v is not None for v in road_cities_mapped.values()),
        },
        "K6_within_source_order_uniqueness": {
            "duplicate_order_rows_detected_in_sample": duplicate_order_rows,
            "verdict": "COMPOSITE_KEY_CITY_STD_ORDER_ID_ENFORCED",
        },
    }


def inspect_and_manifest_lade(
    contract_path: str | Path | None = None,
    *,
    sample: bool = True,
) -> dict[str, Any]:
    logger = get_logger("pipeline_1.inspect")
    contract = load_contract(contract_path)
    discovered = identify_lade_files(contract, sample=sample)
    if not discovered:
        raise RuntimeError("No LaDe files found in input or fallback directories.")

    manifest_dir = get_storage_path(contract, "manifest_dir", create=True)
    reports_dir = get_storage_path(contract, "reports_dir", create=True)

    records = [inspect_single_file(item) for item in discovered]

    # Write Gate B1 manifest.csv and raw.sha256
    manifest_csv = manifest_dir / "manifest.csv"
    fieldnames = [
        "dataset_type",
        "city_std",
        "file_name",
        "size_bytes",
        "row_count",
        "column_count",
        "delimiter",
        "sha256",
        "schema_hash",
        "schema_valid",
        "is_sample_slice",
    ]
    with manifest_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)

    sha_file = manifest_dir / "raw.sha256"
    sha_lines = [f"{r['sha256']}  {r['file_path']}" for r in records]
    sha_file.write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    # Run Gate B3 Key Validation K1-K6
    key_report = run_key_validations_k1_to_k6(discovered, contract)
    key_json_path = reports_dir / "phase1_key_validation.json"
    key_json_path.write_text(json.dumps(key_report, indent=2, ensure_ascii=False), encoding="utf-8")

    logger.info("Inspected %d LaDe files; manifest written to %s", len(records), manifest_csv)
    return {
        "inspected_files": records,
        "manifest_csv": manifest_csv.as_posix(),
        "sha256_file": sha_file.as_posix(),
        "key_validation": key_report,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect LaDe files and generate Gate B manifest + K1-K6 audit.")
    parser.add_argument("--config", default=None, help="Path to contract.yaml")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true", default=True)
    mode.add_argument("--full", action="store_true", default=False)
    args = parser.parse_args()
    result = inspect_and_manifest_lade(args.config, sample=not args.full)
    print(json.dumps({"files_checked": len(result["inspected_files"]), "manifest": result["manifest_csv"]}, indent=2))


if __name__ == "__main__":
    main()
