# Mục đích: Task 1.2 & 1.4 — Kiểm tra định dạng file, đối chiếu schema, xuất manifest SHA-256 và kiểm chứng khóa K1-K6.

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

# Ánh xạ từng nhóm dữ liệu LaDe tới file đặc tả schema tương ứng
SCHEMA_MAP = {
    "delivery": "dataengineer/configs/schemas/lade_delivery.yaml",
    "pickup": "dataengineer/configs/schemas/lade_pickup.yaml",
    "road_network": "dataengineer/configs/schemas/lade_road_network.yaml",
    "trajectory": "dataengineer/configs/schemas/lade_trajectory.yaml",
}


def detect_delimiter(file_path: Path) -> str:
    # Tự động nhận diện dấu phân cách cột (dấu phẩy ',' ở đơn hàng vs ký tự TAB '\t' ở file roads)
    with file_path.open("r", encoding="utf-8", errors="replace") as f:
        first_line = f.readline()
    return "\t" if ("\t" in first_line and first_line.count("\t") >= first_line.count(",")) else ","


def count_lines_streaming(file_path: Path) -> int:
    # Đếm tổng số dòng dữ liệu theo luồng nhị phân để không nạp cả file lớn vào RAM
    count = 0
    with file_path.open("rb") as f:
        for _ in f:
            count += 1
    return max(0, count - 1)


def inspect_single_file(item: DiscoveredLaDeFile) -> dict[str, Any]:
    # Kiểm tra một file nguồn: tồn tại, đọc được, đủ cột theo schema và tính mã băm SHA-256
    path = item.path
    if not path.exists():
        raise FileNotFoundError(f"Không tìm thấy file LaDe: {path}")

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
        "columns": actual_cols,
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
    # Chạy 6 phép kiểm chứng khóa liên kết (K1-K6) trên dữ liệu thực tế để khóa quy tắc join bảng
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
            duplicate_order_rows += int(df.duplicated(subset=["order_id"]).sum())
            deliv_orders.update(df["order_id"].dropna().str.strip())
            deliv_couriers.update(df["courier_id"].dropna().str.strip())
        elif item.dataset_type == "pickup":
            duplicate_order_rows += int(df.duplicated(subset=["order_id"]).sum())
            pickup_orders.update(df["order_id"].dropna().str.strip())
            pickup_couriers.update(df["courier_id"].dropna().str.strip())
        elif item.dataset_type == "trajectory" and "postman_id" in df.columns:
            traj_postmen.update(df["postman_id"].dropna().str.strip())
        elif item.dataset_type == "road_network" and "city" in df.columns:
            for raw_c in df["city"].dropna().unique():
                road_cities_mapped[str(raw_c)] = resolve_city_std(raw_c, contract)

    return {
        "K1_order_id_collision_delivery_vs_pickup": {
            "delivery_distinct_sampled": len(deliv_orders),
            "pickup_distinct_sampled": len(pickup_orders),
            "colliding_order_ids": len(deliv_orders & pickup_orders),
            "rule": "Cấm join delivery với pickup trên order_id; dùng khóa ghép (city_std, order_id)",
        },
        "K2_courier_identity_alignment": {
            "csv_delivery_vs_pickup_shared_couriers": len(deliv_couriers & pickup_couriers),
            "csv_courier_vs_trajectory_md5_overlap": len((deliv_couriers | pickup_couriers) & traj_postmen),
            "rule": "Gộp được ca làm việc (city_std, courier_id, ds) trong CSV; cấm join sang trajectory MD5",
        },
        "K3_K4_region_and_aoi_isolation": {
            "rule": "ID số nguyên ở CSV tách biệt hoàn toàn với chuỗi băm MD5 ở nhánh quỹ đạo",
        },
        "K5_city_name_standardization": {
            "roads_raw_to_city_std": road_cities_mapped,
            "all_mapped_cleanly": all(v is not None for v in road_cities_mapped.values()),
        },
        "K6_within_source_order_uniqueness": {
            "duplicate_order_rows_detected_in_sample": duplicate_order_rows,
            "rule": "Khử trùng theo cặp khóa (city_std, order_id) khi làm sạch và nạp Warehouse",
        },
    }


def inspect_and_manifest_lade(
    contract_path: str | Path | None = None,
    *,
    sample: bool = True,
) -> dict[str, Any]:
    # Thực hiện trọn gói bước khảo sát dữ liệu LaDe (phục vụ Notebook 00 và Gate B)
    logger = get_logger("pipeline_1.inspect")
    contract = load_contract(contract_path)
    discovered = identify_lade_files(contract, sample=sample)
    if not discovered:
        raise RuntimeError("Không tìm thấy file dữ liệu LaDe nào trong thư mục đầu vào.")

    manifest_dir = get_storage_path(contract, "manifest_dir", create=True)
    reports_dir = get_storage_path(contract, "reports_dir", create=True)

    # Bước 1: Kiểm tra từng file và ghi bảng kê manifest.csv + raw.sha256
    records = [inspect_single_file(item) for item in discovered]
    manifest_csv = manifest_dir / "manifest.csv"
    fieldnames = [
        "dataset_type", "city_std", "file_name", "size_bytes", "row_count",
        "column_count", "delimiter", "sha256", "schema_hash", "schema_valid", "is_sample_slice",
    ]
    with manifest_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)

    sha_file = manifest_dir / "raw.sha256"
    sha_file.write_text("\n".join(f"{r['sha256']}  {r['file_path']}" for r in records) + "\n", encoding="utf-8")

    # Bước 2: Chạy kiểm chứng khóa K1-K6 và lưu báo cáo tổng quan cho cả 3 thành viên DE
    key_report = run_key_validations_k1_to_k6(discovered, contract)
    (reports_dir / "phase1_key_validation.json").write_text(
        json.dumps(key_report, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    overview_payload = {
        "collection_period_kdd24_paper": "2022-05-01 to 2022-10-31 (5 cities in China)",
        "inspected_files_count": len(records),
        "inspected_files": records,
        "key_validation": key_report,
    }
    overview_file = reports_dir / "00_lade_schema_overview.json"
    overview_file.write_text(
        json.dumps(overview_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    logger.info("Đã kiểm tra %d file LaDe và xuất manifest tại %s", len(records), manifest_csv)
    return {
        "inspected_files": records,
        "manifest_csv": manifest_csv.as_posix(),
        "sha256_file": sha_file.as_posix(),
        "schema_overview_json": overview_file.as_posix(),
        "key_validation": key_report,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Khảo sát file LaDe, tạo manifest SHA-256 và kiểm chứng khóa K1-K6.")
    parser.add_argument("--config", default=None, help="Đường dẫn tới contract.yaml")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true", default=True)
    mode.add_argument("--full", action="store_true", default=False)
    args = parser.parse_args()
    result = inspect_and_manifest_lade(args.config, sample=not args.full)
    print(json.dumps({"files_checked": len(result["inspected_files"]), "manifest": result["manifest_csv"]}, indent=2))


if __name__ == "__main__":
    main()
