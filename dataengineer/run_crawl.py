#!/usr/bin/env python3
"""
One-command quick runner & tester for Pipeline 2 (Open-Meteo & OpenStreetMap Overpass API).

Runs directly with plain Python (no FastAPI server, Docker, Prefect, or MinIO required):
  python run_crawl.py --source open_meteo
  python run_crawl.py --source openstreetmap
  python run_crawl.py --source all

Optional: pass --to-lakehouse inside the Poetry/Docker environment to also upload to MinIO + DuckDB.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.crawlers import OpenMeteoCollector, OpenStreetMapCollector  # noqa: E402


def _write_preview_csv(records: list[dict[str, Any]], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not records:
        out_path.write_text("", encoding="utf-8")
        return out_path
    fieldnames = list(records[0].keys())
    with out_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)
    return out_path


def _print_samples(title: str, records: list[dict[str, Any]], limit: int = 3) -> None:
    print(f"  -> {title}: {len(records)} rows")
    for idx, row in enumerate(records[:limit], start=1):
        print(f"     [{idx}] {json.dumps(row, ensure_ascii=False)}")


def run_open_meteo(args: argparse.Namespace) -> bool:
    print("\n=== [1] OPEN-METEO ===")
    cities = args.cities or ["jl", "yt"]
    if args.to_lakehouse:
        from src.flows.external_pipeline import crawl_open_meteo_flow

        res = crawl_open_meteo_flow(
            cities=cities,
            mode=args.meteo_mode,
            start_date=args.start_date,
            end_date=args.end_date,
            past_days=args.past_days,
            forecast_days=args.forecast_days,
            upload_minio=not args.no_minio,
            sync_duckdb=not args.no_duckdb,
        )
        print("  STATUS  :", res["status"])
        print("  BATCH   :", res["batch_id"])
        print("  RAW DIR :", res["batch_dir"])
        for tbl_key, tbl_info in res.get("tables", {}).items():
            print(f"  TABLE   : {tbl_key} -> {tbl_info['parquet_stats']['rows']} rows")
        return True

    collector = OpenMeteoCollector(
        configs_dir=ROOT_DIR / "configs",
        raw_storage_dir=ROOT_DIR / "storage" / "raw_storage",
    )
    out = collector.collect(
        cities=cities,
        mode=args.meteo_mode,
        start_date=args.start_date,
        end_date=args.end_date,
        past_days=args.past_days,
        forecast_days=args.forecast_days,
    )
    batch_dir = Path(out["batch_dir"])
    parsed = collector.parse_batch_from_raw(batch_dir)

    hourly_csv = _write_preview_csv(parsed["hourly"], batch_dir / "extracted" / "weather_hourly.csv")
    daily_csv = _write_preview_csv(parsed["daily"], batch_dir / "extracted" / "weather_daily.csv")

    print("  STATUS    :", out["metadata"]["status"])
    print("  BATCH ID  :", out["metadata"]["batch_id"])
    print("  RAW DIR   :", batch_dir / "original")
    print("  METADATA  :", batch_dir / "metadata.json")
    print("  CSV HOURLY:", hourly_csv)
    print("  CSV DAILY :", daily_csv)
    _print_samples("weather_hourly", parsed["hourly"], limit=args.preview)
    _print_samples("weather_daily", parsed["daily"], limit=args.preview)
    return True


def run_openstreetmap(args: argparse.Namespace) -> bool:
    print("\n=== [2] OPENSTREETMAP (OVERPASS API) ===")
    cities = args.cities or ["yt"]
    if args.to_lakehouse:
        from src.flows.external_pipeline import crawl_openstreetmap_flow

        res = crawl_openstreetmap_flow(
            cities=cities,
            mode=args.osm_mode,
            tile_deg=args.tile_deg,
            upload_minio=not args.no_minio,
            sync_duckdb=not args.no_duckdb,
        )
        print("  STATUS  :", res["status"])
        print("  BATCH   :", res["batch_id"])
        print("  RAW DIR :", res["batch_dir"])
        print("  ROWS    :", res["parquet_stats"]["rows"])
        return True

    collector = OpenStreetMapCollector(
        configs_dir=ROOT_DIR / "configs",
        raw_storage_dir=ROOT_DIR / "storage" / "raw_storage",
    )
    out = collector.collect(cities=cities, mode=args.osm_mode, tile_deg=args.tile_deg)
    batch_dir = Path(out["batch_dir"])
    records = collector.parse_batch_from_raw(batch_dir)

    places_csv = _write_preview_csv(records, batch_dir / "extracted" / "osm_places.csv")

    print("  STATUS   :", out["metadata"]["status"])
    print("  BATCH ID :", out["metadata"]["batch_id"])
    print("  RAW DIR  :", batch_dir / "original")
    print("  METADATA :", batch_dir / "metadata.json")
    print("  CSV OUT  :", places_csv)
    _print_samples("osm_places", records, limit=args.preview)
    return True


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Quick 1-command crawler runner for Pipeline 2 (Open-Meteo & OpenStreetMap)."
    )
    parser.add_argument(
        "--source",
        choices=["open_meteo", "openstreetmap", "all"],
        default="open_meteo",
        help="Which source to crawl (default: open_meteo)",
    )
    parser.add_argument(
        "--cities",
        nargs="+",
        choices=["jl", "yt", "sh", "hz", "cq"],
        default=None,
        help="City codes to crawl (default: jl yt for Open-Meteo; yt for OSM)",
    )
    parser.add_argument("--meteo-mode", choices=["archive", "forecast"], default="archive")
    parser.add_argument("--start-date", default="2023-07-01", help="Archive start date YYYY-MM-DD")
    parser.add_argument("--end-date", default="2023-07-03", help="Archive end date YYYY-MM-DD")
    parser.add_argument("--past-days", type=int, default=2, help="Forecast past_days")
    parser.add_argument("--forecast-days", type=int, default=7, help="Forecast forecast_days")
    parser.add_argument("--osm-mode", choices=["sample", "full"], default="sample")
    parser.add_argument("--tile-deg", type=float, default=None, help="Tile size in degrees (OSM full mode)")
    parser.add_argument("--preview", type=int, default=2, help="Number of sample rows to print")
    parser.add_argument(
        "--to-lakehouse",
        action="store_true",
        help="Also run Prefect flow to push Parquet to MinIO and UPSERT into DuckDB",
    )
    parser.add_argument("--no-minio", action="store_true", help="Skip MinIO upload (with --to-lakehouse)")
    parser.add_argument("--no-duckdb", action="store_true", help="Skip DuckDB upsert (with --to-lakehouse)")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    sources = ["open_meteo", "openstreetmap"] if args.source == "all" else [args.source]
    all_ok = True

    for src in sources:
        try:
            if src == "open_meteo":
                run_open_meteo(args)
            elif src == "openstreetmap":
                run_openstreetmap(args)
        except Exception as exc:  # noqa: BLE001
            all_ok = False
            print(f"  [FAILED] {src}: {exc}", file=sys.stderr)
            print("  (Xem metadata.json trong storage/raw_storage/pipeline_2/ de biet chi tiet loi.)", file=sys.stderr)

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
