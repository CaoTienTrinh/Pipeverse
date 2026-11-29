"""
Pipeverse — Demo Environment Preparation & Handover Seeder (ClickUp Tasks Due 31/01/2027).

Modes:
  1. `--mode offline-seed`: Seeds Platform DB (PostgreSQL or local SQLite) with the full
     35-DAG topology, cross-DAG links, historical runs across all 4 groups, and an active
     `E-01` failed `sales_etl` run — allowing Frontend, 3D, Backend, and AI teams to rehearse
     and develop without needing Airflow Docker running.
  2. `--mode live`: Verifies live Airflow 3 health, runs Alembic upgrade, syncs live DAGs
     into Platform PostgreSQL, and resets demo CSV/flags cleanly for Demo Day.

Usage:
  python scripts/prepare_demo_env.py --mode offline-seed --db-url sqlite+aiosqlite:///./demo_preview.sqlite3
  python scripts/prepare_demo_env.py --mode live
"""
from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
AIRFLOW_DIR = REPO_ROOT / "airflow"
for p in (str(REPO_ROOT), str(BACKEND_DIR), str(AIRFLOW_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker  # noqa: E402

from airflow.failure_cases.toggle_failure import reset_all_scenarios  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import build_async_engine  # noqa: E402
from app.integration import AirflowAdapter, IntegrationFacade  # noqa: E402
from tests.integration.conftest import StatefulAirflow3ClusterMock  # noqa: E402


async def prepare_demo_environment(
    *,
    mode: str = "offline-seed",
    db_url: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    target_db_url = db_url or settings.database_url

    # Run official Alembic migration to head so alembic_version is always tracked
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", target_db_url)
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")

    engine = build_async_engine(target_db_url, echo=False)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    if mode == "offline-seed":
        cluster_sim = StatefulAirflow3ClusterMock(generated_count=32)
        adapter = AirflowAdapter(settings, transport=cluster_sim.build_transport())
    else:
        reset_all_scenarios()
        adapter = AirflowAdapter(settings)

    facade = IntegrationFacade(
        adapter=adapter,
        session_factory=session_factory,
        settings=settings,
    )

    try:
        health = await facade.check_orchestrator_health()
        if not health.is_healthy and mode == "live":
            return {
                "ready": False,
                "mode": mode,
                "error": f"Airflow API Server is not healthy: {health.error}",
            }

        snapshot = await facade.sync_topology_once()

        if mode == "offline-seed":
            # Seed a clean historical run + an active E-01 failed run for immediate 3D & AI testing
            cluster_sim.e01_fixed = True
            await facade.trigger_pipeline("sales_etl", conf={"seed": "historical_ok"})
            cluster_sim.e01_fixed = False
            await facade.trigger_pipeline("sales_etl", conf={"inject_error": "E-01"})

        deltas = await facade.sync_operational_once(force_all=True)

        async with session_factory() as session:
            overview = await facade.history.get_system_overview_metrics(session)

        return {
            "ready": True,
            "mode": mode,
            "database_url": target_db_url,
            "synced_dags": len(snapshot.dags),
            "synced_tasks": len(snapshot.tasks),
            "synced_cross_dag_edges": len(snapshot.dependencies),
            "dags_by_group": overview.dags_by_group,
            "failed_dags_seeded": overview.failed_dags,
            "delta_events_prepared": len(deltas),
        }
    finally:
        await facade.aclose()
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare & Seed Pipeverse Demo Environment")
    parser.add_argument(
        "--mode",
        choices=("offline-seed", "live"),
        default="offline-seed",
        help="Seed Platform DB offline for UI/3D/AI dev, or sync from live Docker Airflow 3",
    )
    parser.add_argument(
        "--db-url",
        default=None,
        help="Optional override DATABASE_URL (e.g. sqlite+aiosqlite:///./demo.sqlite3)",
    )
    args = parser.parse_args()
    summary = asyncio.run(prepare_demo_environment(mode=args.mode, db_url=args.db_url))
    print("=== PIPEVERSE DEMO ENVIRONMENT SUMMARY ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    if not summary.get("ready"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
