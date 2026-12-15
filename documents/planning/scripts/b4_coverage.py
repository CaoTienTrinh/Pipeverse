from __future__ import annotations

import argparse
import csv
import gc
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import pandas as pd

from gate_b_common import (
    DEFAULT_DATA_DIR,
    DEFAULT_EVIDENCE_DIR,
    EXPECTED_FILES,
    ROADS_COLS,
    iter_csv_chunks,
    iter_roads_chunks,
    load_pickle_df,
    normalize_city,
    save_json,
)


def _accumulate_df_coverage(
    df: pd.DataFrame,
    source_name: str,
    city_col: str,
    ds_col: Optional[str],
    check_cols: List[str],
    stats: Dict[tuple, dict],
) -> None:
    cities = (
        normalize_city(df[city_col])
        if city_col in df.columns
        else pd.Series(["N/A"] * len(df), index=df.index)
    )
    work = df.assign(_city_std=cities.astype("category"))

    for city_val, grp in work.groupby("_city_std", observed=True, sort=False):
        key = (source_name, str(city_val))
        if key not in stats:
            stats[key] = {
                "source": source_name,
                "city_std": str(city_val),
                "row_count": 0,
                "ds_set": set(),
                "null_counts": defaultdict(int),
            }
        rec = stats[key]
        rec["row_count"] += int(len(grp))
        if ds_col and ds_col in grp.columns:
            rec["ds_set"].update(grp[ds_col].dropna().astype(str).unique().tolist())
        for col in check_cols:
            if col in grp.columns:
                rec["null_counts"][col] += int(grp[col].isna().sum())


def run_coverage(
    data_dir: Path = DEFAULT_DATA_DIR,
    out_csv: Path = DEFAULT_EVIDENCE_DIR / "b4_coverage.csv",
    out_json: Path = DEFAULT_EVIDENCE_DIR / "b4_coverage.json",
    sample_rows: Optional[int] = None,
) -> None:
    print(f"[START B4] Mode={'SAMPLE(' + str(sample_rows) + ')' if sample_rows else 'FULL'}")
    stats: Dict[tuple, dict] = {}

    # 1. delivery_all
    deliv_cols = [
        "order_id", "region_id", "city", "courier_id", "lng", "lat", "aoi_id", "aoi_type",
        "accept_time", "accept_gps_time", "accept_gps_lng", "accept_gps_lat",
        "delivery_time", "delivery_gps_time", "delivery_gps_lng", "delivery_gps_lat", "ds",
    ]
    for meta in [m for m in EXPECTED_FILES if m["group"] == "delivery_all"]:
        fpath = data_dir / meta["rel_path"]
        if fpath.exists():
            for chunk in iter_csv_chunks(fpath, usecols=deliv_cols, sample_rows=sample_rows):
                _accumulate_df_coverage(chunk, "delivery_all", "city", "ds", deliv_cols, stats)

    # 2. pickup_all
    pickup_cols = [
        "order_id", "region_id", "city", "courier_id", "accept_time",
        "time_window_start", "time_window_end", "lng", "lat", "aoi_id", "aoi_type",
        "pickup_time", "pickup_gps_time", "pickup_gps_lng", "pickup_gps_lat",
        "accept_gps_time", "accept_gps_lng", "accept_gps_lat", "ds",
    ]
    for meta in [m for m in EXPECTED_FILES if m["group"] == "pickup_all"]:
        fpath = data_dir / meta["rel_path"]
        if fpath.exists():
            for chunk in iter_csv_chunks(fpath, usecols=pickup_cols, sample_rows=sample_rows):
                _accumulate_df_coverage(chunk, "pickup_all", "city", "ds", pickup_cols, stats)

    # 3. delivery_traj_pkl
    postman_city_map: Dict[str, Set[str]] = defaultdict(set)
    pkl_user_ds_records: Dict[str, List[Tuple[str, str, str]]] = {}

    df_deliv_pkl = load_pickle_df(
        data_dir / "data_with_trajectory_20s/delivery_five_cities.pkl.xz",
        sample_rows=sample_rows,
    )
    deliv_cities = normalize_city(df_deliv_pkl["from_city_name"]).astype(str)
    _accumulate_df_coverage(df_deliv_pkl, "delivery_traj_pkl", "from_city_name", "ds", list(df_deliv_pkl.columns), stats)
    pkl_user_ds_records["delivery_traj_pkl"] = list(
        zip(deliv_cities, df_deliv_pkl["delivery_user_id"].astype(str), df_deliv_pkl["ds"].astype(str))
    )
    for uid, c in zip(df_deliv_pkl["delivery_user_id"].astype(str), deliv_cities):
        postman_city_map[uid].add(c)
    del df_deliv_pkl
    gc.collect()

    # 4. pickup_traj_pkl
    df_pickup_pkl = load_pickle_df(
        data_dir / "data_with_trajectory_20s/pickup_five_cities.pkl.xz",
        sample_rows=sample_rows,
    )
    pickup_cities = normalize_city(df_pickup_pkl["from_city_name"]).astype(str)
    _accumulate_df_coverage(df_pickup_pkl, "pickup_traj_pkl", "from_city_name", "ds", list(df_pickup_pkl.columns), stats)
    pkl_user_ds_records["pickup_traj_pkl"] = list(
        zip(pickup_cities, df_pickup_pkl["delivery_user_id"].astype(str), df_pickup_pkl["ds"].astype(str))
    )
    for uid, c in zip(df_pickup_pkl["delivery_user_id"].astype(str), pickup_cities):
        postman_city_map[uid].add(c)
    del df_pickup_pkl
    gc.collect()

    # 5. traj_20s & tính tỷ lệ khớp (user_id, ds) theo từng thành phố
    resolved_postman_city = {
        uid: (next(iter(cs)) if len(cs) == 1 else "MULTI_CITY:" + "|".join(sorted(cs)))
        for uid, cs in postman_city_map.items()
    }
    df_traj = load_pickle_df(
        data_dir / "data_with_trajectory_20s/courier_detailed_trajectory_20s.pkl.xz",
        sample_rows=sample_rows,
    )
    df_traj["inferred_city"] = df_traj["postman_id"].astype(str).map(resolved_postman_city).fillna("UNMAPPED_IN_PKL")
    _accumulate_df_coverage(df_traj, "traj_20s", "inferred_city", "ds", ["ds", "postman_id", "gps_time", "lat", "lng"], stats)

    traj_pairs = set(zip(df_traj["postman_id"].astype(str), df_traj["ds"].astype(str)))
    del df_traj
    gc.collect()

    traj_match_stats: Dict[Tuple[str, str], Dict[str, float]] = {}
    for tbl, triples in pkl_user_ds_records.items():
        city_tot: Dict[str, int] = defaultdict(int)
        city_hit: Dict[str, int] = defaultdict(int)
        for c, uid, d in triples:
            city_tot[c] += 1
            if (uid, d) in traj_pairs:
                city_hit[c] += 1
        for c, tot in city_tot.items():
            hit = city_hit[c]
            traj_match_stats[(tbl, c)] = {
                "matched_rows": hit,
                "matched_pct": round(hit / max(tot, 1) * 100, 2),
            }

    # 6. roads.csv
    for chunk in iter_roads_chunks(data_dir / "road-network/roads.csv", usecols=ROADS_COLS, sample_rows=sample_rows):
        _accumulate_df_coverage(chunk, "roads", "city", None, ROADS_COLS, stats)

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    summary_rows = []
    for (src, city), rec in sorted(stats.items()):
        ds_sorted = sorted(rec["ds_set"], key=lambda x: int(x) if x.isdigit() else 999999)
        all_null_pct = {
            col: round(cnt / max(rec["row_count"], 1) * 100, 4)
            for col, cnt in sorted(rec["null_counts"].items())
        }
        non_zero_nulls = {col: pct for col, pct in all_null_pct.items() if pct > 0}
        m_info = traj_match_stats.get((src, city), {})
        summary_rows.append({
            "source": src,
            "city_std": city,
            "row_count": rec["row_count"],
            "ds_nunique": len(ds_sorted),
            "ds_min": ds_sorted[0] if ds_sorted else "N/A",
            "ds_max": ds_sorted[-1] if ds_sorted else "N/A",
            "traj_matched_rows": m_info.get("matched_rows", ""),
            "traj_matched_pct": m_info.get("matched_pct", ""),
            "columns_with_null_pct": json.dumps(non_zero_nulls, ensure_ascii=False),
            "all_columns_null_pct": all_null_pct,
        })

    csv_fields = [
        "source", "city_std", "row_count", "ds_nunique", "ds_min", "ds_max",
        "traj_matched_rows", "traj_matched_pct", "columns_with_null_pct",
    ]
    with out_csv.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for r in summary_rows:
            writer.writerow({k: r[k] for k in csv_fields})

    save_json(
        {
            "meta": {
                "audited_at_utc": datetime.now(timezone.utc).isoformat(),
                "mode": "sample" if sample_rows else "full",
                "sample_rows": sample_rows,
            },
            "coverage_matrix": summary_rows,
        },
        out_json,
    )
    print(f"[DONE B4] Saved {out_csv} and {out_json}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Gate B4: Coverage matrix & null audit.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--out-csv", type=Path, default=DEFAULT_EVIDENCE_DIR / "b4_coverage.csv")
    parser.add_argument("--out-json", type=Path, default=DEFAULT_EVIDENCE_DIR / "b4_coverage.json")
    parser.add_argument("--sample", type=int, default=None, help="Limit rows per file/table for fast dry-run")
    args = parser.parse_args()
    run_coverage(args.data_dir, args.out_csv, args.out_json, args.sample)