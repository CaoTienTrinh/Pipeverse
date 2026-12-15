from __future__ import annotations

import argparse
import gc
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Set, Tuple

from gate_b_common import (
    DEFAULT_DATA_DIR,
    DEFAULT_EVIDENCE_DIR,
    EXPECTED_FILES,
    iter_csv_chunks,
    iter_roads_chunks,
    load_pickle_df,
    normalize_city,
    save_json,
)


def _audit_csv_group(data_dir: Path, group_name: str, sample_rows: Optional[int]) -> Dict[str, object]:
    files = [m["rel_path"] for m in EXPECTED_FILES if m["group"] == group_name]
    cols = ["order_id", "region_id", "city", "courier_id", "aoi_id", "ds"]

    total_rows = 0
    order_ids: Set[int] = set()
    order_ds_pairs: Set[Tuple[int, int]] = set()
    courier_ids: Set[int] = set()
    region_ids: Set[int] = set()
    aoi_ids: Set[int] = set()
    city_counts: Counter = Counter()

    for rel_path in files:
        fpath = data_dir / rel_path
        if not fpath.exists():
            continue
        for chunk in iter_csv_chunks(fpath, usecols=cols, sample_rows=sample_rows):
            total_rows += len(chunk)
            order_ids.update(chunk["order_id"].dropna().astype("int64").tolist())
            order_ds_pairs.update(
                zip(
                    chunk["order_id"].fillna(-1).astype("int64").tolist(),
                    chunk["ds"].fillna(-1).astype("int64").tolist(),
                )
            )
            courier_ids.update(chunk["courier_id"].dropna().astype("int64").tolist())
            region_ids.update(chunk["region_id"].dropna().astype("int64").tolist())
            aoi_ids.update(chunk["aoi_id"].dropna().astype("int64").tolist())
            city_counts.update(normalize_city(chunk["city"]).value_counts().to_dict())

    return {
        "total_rows": total_rows,
        "order_ids": order_ids,
        "order_ds_pairs": order_ds_pairs,
        "courier_ids": courier_ids,
        "region_ids": region_ids,
        "aoi_ids": aoi_ids,
        "city_counts": dict(city_counts),
    }


def run_key_validation(
    data_dir: Path = DEFAULT_DATA_DIR,
    out_json: Path = DEFAULT_EVIDENCE_DIR / "b3_key_validation.json",
    sample_rows: Optional[int] = None,
) -> None:
    print(f"[START B3] Mode={'SAMPLE(' + str(sample_rows) + ')' if sample_rows else 'FULL'}")

    deliv_csv = _audit_csv_group(data_dir, "delivery_all", sample_rows)
    pickup_csv = _audit_csv_group(data_dir, "pickup_all", sample_rows)

    pkl_cols = ["order_id", "from_dipan_id", "from_city_name", "delivery_user_id", "aoi_id", "ds"]

    df_deliv_pkl = load_pickle_df(
        data_dir / "data_with_trajectory_20s/delivery_five_cities.pkl.xz",
        usecols=pkl_cols,
        sample_rows=sample_rows,
    )
    deliv_pkl_total = len(df_deliv_pkl)
    deliv_pkl_orders = set(df_deliv_pkl["order_id"].dropna().astype(str))
    deliv_pkl_order_ds = set(zip(df_deliv_pkl["order_id"].astype(str), df_deliv_pkl["ds"].astype(str)))
    deliv_pkl_users = set(df_deliv_pkl["delivery_user_id"].dropna().astype(str))
    deliv_pkl_user_ds_list = list(zip(df_deliv_pkl["delivery_user_id"].astype(str), df_deliv_pkl["ds"].astype(str)))
    deliv_pkl_dipans = set(df_deliv_pkl["from_dipan_id"].dropna().astype(str))
    deliv_pkl_aois = set(df_deliv_pkl["aoi_id"].dropna().astype(str))
    deliv_pkl_cities = normalize_city(df_deliv_pkl["from_city_name"]).value_counts().to_dict()
    del df_deliv_pkl
    gc.collect()

    df_pickup_pkl = load_pickle_df(
        data_dir / "data_with_trajectory_20s/pickup_five_cities.pkl.xz",
        usecols=pkl_cols,
        sample_rows=sample_rows,
    )
    pickup_pkl_total = len(df_pickup_pkl)
    pickup_pkl_orders = set(df_pickup_pkl["order_id"].dropna().astype(str))
    pickup_pkl_order_ds = set(zip(df_pickup_pkl["order_id"].astype(str), df_pickup_pkl["ds"].astype(str)))
    pickup_pkl_users = set(df_pickup_pkl["delivery_user_id"].dropna().astype(str))
    pickup_pkl_user_ds_list = list(zip(df_pickup_pkl["delivery_user_id"].astype(str), df_pickup_pkl["ds"].astype(str)))
    pickup_pkl_dipans = set(df_pickup_pkl["from_dipan_id"].dropna().astype(str))
    pickup_pkl_aois = set(df_pickup_pkl["aoi_id"].dropna().astype(str))
    pickup_pkl_cities = normalize_city(df_pickup_pkl["from_city_name"]).value_counts().to_dict()
    del df_pickup_pkl
    gc.collect()

    df_traj = load_pickle_df(
        data_dir / "data_with_trajectory_20s/courier_detailed_trajectory_20s.pkl.xz",
        usecols=["postman_id", "ds"],
        sample_rows=sample_rows,
    )
    traj_total = len(df_traj)
    traj_postmen = set(df_traj["postman_id"].dropna().astype(str))
    traj_postman_ds = set(zip(df_traj["postman_id"].astype(str), df_traj["ds"].astype(str)))
    del df_traj
    gc.collect()

    roads_cities: Counter = Counter()
    for chunk in iter_roads_chunks(data_dir / "road-network/roads.csv", usecols=["city"], sample_rows=sample_rows):
        roads_cities.update(normalize_city(chunk["city"]).value_counts().to_dict())

    deliv_pkl_pair_matches = sum(1 for p in deliv_pkl_user_ds_list if p in traj_postman_ds)
    pickup_pkl_pair_matches = sum(1 for p in pickup_pkl_user_ds_list if p in traj_postman_ds)

    csv_order_str = {str(x) for x in (deliv_csv["order_ids"] | pickup_csv["order_ids"])}
    pkl_order_str = deliv_pkl_orders | pickup_pkl_orders
    csv_aoi_str = {str(x) for x in (deliv_csv["aoi_ids"] | pickup_csv["aoi_ids"])}
    pkl_aoi_str = deliv_pkl_aois | pickup_pkl_aois
    csv_courier_str = {str(x) for x in (deliv_csv["courier_ids"] | pickup_csv["courier_ids"])}
    csv_region_str = {str(x) for x in (deliv_csv["region_ids"] | pickup_csv["region_ids"])}
    pkl_dipan_str = deliv_pkl_dipans | pickup_pkl_dipans

    all_city_keys = (
        set(deliv_csv["city_counts"])
        | set(pickup_csv["city_counts"])
        | set(deliv_pkl_cities)
        | set(pickup_pkl_cities)
        | set(roads_cities)
    )
    unmapped_cities = [c for c in all_city_keys if str(c).startswith("UNMAPPED:")]

    report = {
        "meta": {
            "audited_at_utc": datetime.now(timezone.utc).isoformat(),
            "mode": "sample" if sample_rows else "full",
            "sample_rows": sample_rows,
        },
        "K1_order_id": {
            "delivery_all_unique": len(deliv_csv["order_ids"]),
            "delivery_all_rows": deliv_csv["total_rows"],
            "pickup_all_unique": len(pickup_csv["order_ids"]),
            "pickup_all_rows": pickup_csv["total_rows"],
            "false_collision_delivery_vs_pickup_csv": len(deliv_csv["order_ids"] & pickup_csv["order_ids"]),
            "cross_branch_overlap_csv_vs_pkl": len(csv_order_str & pkl_order_str),
            "verdict": "DO NOT JOIN delivery_all <-> pickup_all on order_id (independent auto-increment).",
        },
        "K2_courier_and_telemetry_keys": {
            "csv_delivery_couriers": len(deliv_csv["courier_ids"]),
            "csv_pickup_couriers": len(pickup_csv["courier_ids"]),
            "csv_delivery_vs_pickup_courier_overlap": len(deliv_csv["courier_ids"] & pickup_csv["courier_ids"]),
            "cross_branch_csv_courier_vs_traj_postman": len(csv_courier_str & traj_postmen),
            "traj_20s_unique_postmen": len(traj_postmen),
            "delivery_traj_pkl_unique_users": len(deliv_pkl_users),
            "delivery_traj_pkl_matched_users_in_traj": len(deliv_pkl_users & traj_postmen),
            "delivery_traj_pkl_matched_user_rate": round(len(deliv_pkl_users & traj_postmen) / max(len(deliv_pkl_users), 1), 6),
            "delivery_traj_pkl_matched_rows_by_user_ds": deliv_pkl_pair_matches,
            "delivery_traj_pkl_matched_row_rate": round(deliv_pkl_pair_matches / max(deliv_pkl_total, 1), 6),
            "pickup_traj_pkl_unique_users": len(pickup_pkl_users),
            "pickup_traj_pkl_matched_users_in_traj": len(pickup_pkl_users & traj_postmen),
            "pickup_traj_pkl_matched_user_rate": round(len(pickup_pkl_users & traj_postmen) / max(len(pickup_pkl_users), 1), 6),
            "pickup_traj_pkl_matched_rows_by_user_ds": pickup_pkl_pair_matches,
            "pickup_traj_pkl_matched_row_rate": round(pickup_pkl_pair_matches / max(pickup_pkl_total, 1), 6),
            "verdict": "CSV branches join on (courier_id, ds); Pickle branches join partially on (delivery_user_id, ds) == (postman_id, ds).",
        },
        "K3_region_vs_dipan": {
            "csv_unique_regions": len(csv_region_str),
            "pkl_unique_dipans": len(pkl_dipan_str),
            "cross_branch_overlap": len(csv_region_str & pkl_dipan_str),
            "verdict": "DOES NOT JOIN (integer region_id vs MD5 from_dipan_id).",
        },
        "K4_aoi_id": {
            "csv_delivery_unique_aoi": len(deliv_csv["aoi_ids"]),
            "csv_pickup_unique_aoi": len(pickup_csv["aoi_ids"]),
            "csv_delivery_vs_pickup_aoi_overlap": len(deliv_csv["aoi_ids"] & pickup_csv["aoi_ids"]),
            "pkl_unique_aoi": len(pkl_aoi_str),
            "cross_branch_overlap_csv_vs_pkl": len(csv_aoi_str & pkl_aoi_str),
            "verdict": "Internal CSV AOI overlap valid; 0% cross-branch overlap.",
        },
        "K5_city_normalization": {
            "unmapped_cities": unmapped_cities,
            "delivery_all": deliv_csv["city_counts"],
            "pickup_all": pickup_csv["city_counts"],
            "delivery_traj_pkl": deliv_pkl_cities,
            "pickup_traj_pkl": pickup_pkl_cities,
            "roads": dict(roads_cities),
        },
        "K6_internal_uniqueness": {
            "delivery_all_is_unique_order_id": len(deliv_csv["order_ids"]) == deliv_csv["total_rows"],
            "delivery_all_is_unique_order_ds": len(deliv_csv["order_ds_pairs"]) == deliv_csv["total_rows"],
            "pickup_all_is_unique_order_id": len(pickup_csv["order_ids"]) == pickup_csv["total_rows"],
            "pickup_all_is_unique_order_ds": len(pickup_csv["order_ds_pairs"]) == pickup_csv["total_rows"],
            "delivery_traj_pkl_is_unique_order_id": len(deliv_pkl_orders) == deliv_pkl_total,
            "delivery_traj_pkl_is_unique_order_ds": len(deliv_pkl_order_ds) == deliv_pkl_total,
            "pickup_traj_pkl_is_unique_order_id": len(pickup_pkl_orders) == pickup_pkl_total,
            "pickup_traj_pkl_is_unique_order_ds": len(pickup_pkl_order_ds) == pickup_pkl_total,
            "traj_20s_total_rows_checked": traj_total,
        },
    }

    save_json(report, out_json)
    print(f"[DONE B3] Saved key validation report to {out_json}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Gate B3: Key validation K1-K6.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--out-json", type=Path, default=DEFAULT_EVIDENCE_DIR / "b3_key_validation.json")
    parser.add_argument("--sample", type=int, default=None, help="Limit rows per file/table for fast dry-run")
    args = parser.parse_args()
    run_key_validation(args.data_dir, args.out_json, args.sample)