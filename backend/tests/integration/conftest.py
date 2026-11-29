from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

from alembic import command
from alembic.config import Config
import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[3]
AIRFLOW_DIR = REPO_ROOT / "airflow"
for p in (str(REPO_ROOT), str(AIRFLOW_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from airflow.generator.dag_factory import build_mesh_blueprints  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.db.session import build_async_engine  # noqa: E402


class StatefulAirflow3ClusterMock:
    """
    Realistic stateful simulator of a 35-DAG Apache Airflow 3.3 cluster (`/api/v2`)
    supporting pagination, cross-DAG assets/triggers/sensors, failure injection (E-01..E-04),
    pause/unpause, and clearTaskInstances (Retry) recovery transitions.
    """

    def __init__(self, generated_count: int = 32) -> None:
        self.dags: dict[str, dict[str, Any]] = {}
        self.tasks_by_dag: dict[str, list[dict[str, Any]]] = {}
        self.dep_nodes: list[dict[str, str]] = []
        self.dep_edges: list[dict[str, str]] = []
        self.runs_by_dag: dict[str, list[dict[str, Any]]] = {}
        self.tis_by_run: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.logs_by_ti: dict[tuple[str, str, str, int], str] = {}
        self.e01_fixed: bool = False
        self._run_seq: int = 0

        self._bootstrap_35_dags(generated_count=generated_count)

    def _bootstrap_35_dags(self, generated_count: int) -> None:
        # 1. Register 3 core demo pipelines
        core_specs = [
            ("sales_etl", "sales", "Core Sales ETL pipeline", "0 */6 * * *"),
            ("finance_report", "finance", "Financial reconciliation mart", "AssetTriggered"),
            ("reporting_dashboard", "reporting", "Executive 3D KPI dashboard", "AssetTriggered"),
        ]
        for dag_id, grp, desc, sched in core_specs:
            self.dags[dag_id] = {
                "dag_id": dag_id,
                "description": desc,
                "is_paused": False,
                "timetable_summary": sched,
                "tags": [{"name": grp}, {"name": "core-demo"}, {"name": "p0"}],
                "owners": ["pipeverse-de"],
                "next_dagrun_logical_date": "2026-11-30T00:00:00Z",
            }
            self.runs_by_dag[dag_id] = []

        self.tasks_by_dag["sales_etl"] = [
            {"task_id": "extract_sales", "_task_type": "PythonOperator", "downstream_task_ids": ["validate_sales"]},
            {"task_id": "validate_sales", "_task_type": "PythonOperator", "downstream_task_ids": ["transform_sales"]},
            {"task_id": "transform_sales", "_task_type": "PythonOperator", "downstream_task_ids": ["load_sales"]},
            {
                "task_id": "load_sales",
                "_task_type": "PythonOperator",
                "downstream_task_ids": ["trigger_finance_report"],
                "outlets": [{"uri": "pipeverse://warehouse/clean_sales"}],
            },
            {
                "task_id": "trigger_finance_report",
                "_task_type": "TriggerDagRunOperator",
                "downstream_task_ids": [],
                "trigger_dag_id": "finance_report",
            },
        ]
        self.tasks_by_dag["finance_report"] = [
            {
                "task_id": "wait_sales_settlement",
                "_task_type": "ExternalTaskSensor",
                "downstream_task_ids": ["reconcile_ledger"],
                "external_dag_id": "sales_etl",
                "external_task_id": "load_sales",
            },
            {
                "task_id": "reconcile_ledger",
                "_task_type": "PythonOperator",
                "downstream_task_ids": ["publish_finance_statement"],
                "inlets": [{"uri": "pipeverse://warehouse/clean_sales"}],
            },
            {
                "task_id": "publish_finance_statement",
                "_task_type": "PythonOperator",
                "downstream_task_ids": [],
                "outlets": [{"uri": "pipeverse://mart/finance_summary"}],
            },
        ]
        self.tasks_by_dag["reporting_dashboard"] = [
            {
                "task_id": "aggregate_exec_kpis",
                "_task_type": "PythonOperator",
                "downstream_task_ids": ["build_3d_metrics_cube"],
                "inlets": [
                    {"uri": "pipeverse://warehouse/clean_sales"},
                    {"uri": "pipeverse://mart/finance_summary"},
                ],
            },
            {"task_id": "build_3d_metrics_cube", "_task_type": "PythonOperator", "downstream_task_ids": ["refresh_bi_cache"]},
            {"task_id": "refresh_bi_cache", "_task_type": "PythonOperator", "downstream_task_ids": []},
        ]

        # 2. Register 32 generated mesh DAGs
        blueprints, cross_edges = build_mesh_blueprints(count=generated_count)
        for bp in blueprints:
            self.dags[bp.dag_id] = {
                "dag_id": bp.dag_id,
                "description": bp.description,
                "is_paused": False,
                "timetable_summary": bp.schedule,
                "tags": [{"name": t} for t in bp.tags],
                "owners": [f"{bp.group}-team"],
            }
            self.runs_by_dag[bp.dag_id] = []
            dag_tasks: list[dict[str, Any]] = []
            for t in bp.tasks:
                t_entry: dict[str, Any] = {
                    "task_id": t["task_id"],
                    "_task_type": "PythonOperator",
                    "downstream_task_ids": list(t["downstream"]),
                }
                if t["task_id"] == "ingest_source" and bp.consumed_assets:
                    t_entry["inlets"] = [{"uri": u} for u in bp.consumed_assets]
                if t["task_id"] == "publish_mart" and bp.produced_assets:
                    t_entry["outlets"] = [{"uri": u} for u in bp.produced_assets]
                dag_tasks.append(t_entry)

            for src_dag_id, src_task_id in bp.senses_dags:
                dag_tasks.append(
                    {
                        "task_id": f"wait_{src_dag_id}",
                        "_task_type": "ExternalTaskSensor",
                        "downstream_task_ids": ["ingest_source"],
                        "external_dag_id": src_dag_id,
                        "external_task_id": src_task_id,
                    }
                )
            for tgt_dag_id in bp.triggers_dags:
                dag_tasks.append(
                    {
                        "task_id": f"trigger_{tgt_dag_id}",
                        "_task_type": "TriggerDagRunOperator",
                        "downstream_task_ids": [],
                        "trigger_dag_id": tgt_dag_id,
                    }
                )
            self.tasks_by_dag[bp.dag_id] = dag_tasks

        # Build /dagDependencies nodes & edges for Dataset/Asset connections
        seen_nodes: set[str] = set()

        def _ensure_node(nid: str, ntype: str) -> None:
            if nid not in seen_nodes:
                seen_nodes.add(nid)
                self.dep_nodes.append({"id": nid, "type": ntype})

        core_dataset_links = [
            ("sales_etl", "pipeverse://warehouse/clean_sales", "finance_report"),
            ("sales_etl", "pipeverse://warehouse/clean_sales", "reporting_dashboard"),
            ("finance_report", "pipeverse://mart/finance_summary", "reporting_dashboard"),
        ]
        for src_d, uri, tgt_d in core_dataset_links:
            _ensure_node(f"dag:{src_d}", "dag")
            _ensure_node(f"dataset:{uri}", "dataset")
            _ensure_node(f"dag:{tgt_d}", "dag")
            self.dep_edges.append({"source": f"dag:{src_d}", "target": f"dataset:{uri}"})
            self.dep_edges.append({"source": f"dataset:{uri}", "target": f"dag:{tgt_d}"})

        for edge in cross_edges:
            if edge.dep_type == "dataset":
                _ensure_node(f"dag:{edge.source_dag_id}", "dag")
                _ensure_node(f"dataset:{edge.via}", "dataset")
                _ensure_node(f"dag:{edge.target_dag_id}", "dag")
                self.dep_edges.append({"source": f"dag:{edge.source_dag_id}", "target": f"dataset:{edge.via}"})
                self.dep_edges.append({"source": f"dataset:{edge.via}", "target": f"dag:{edge.target_dag_id}"})

    def _simulate_sales_etl_execution(self, run_id: str, conf: dict[str, Any], try_number: int = 1) -> str:
        err = str(conf.get("inject_error") or "").upper()
        if err == "E-01" and not self.e01_fixed:
            tis = [
                {"task_id": "extract_sales", "state": "success", "duration": 1.1, "try_number": 1},
                {"task_id": "validate_sales", "state": "failed", "duration": 0.8, "try_number": try_number},
                {"task_id": "transform_sales", "state": "upstream_failed", "duration": 0.0, "try_number": 0},
                {"task_id": "load_sales", "state": "upstream_failed", "duration": 0.0, "try_number": 0},
                {"task_id": "trigger_finance_report", "state": "upstream_failed", "duration": 0.0, "try_number": 0},
            ]
            self.logs_by_ti[("sales_etl", run_id, "validate_sales", try_number)] = (
                "[2026-11-29T10:00:05Z] INFO - Reading sales_orders.csv (5 rows)\n"
                "[2026-11-29T10:00:06Z] ERROR - [E-01] SchemaValidationError in sales_orders.csv at line 5 "
                "(order_id=ORD-2026-0042): Column 'amount' expected numeric float64, got invalid string value 'twelve_hundred_usd'."
            )
            self.tis_by_run[("sales_etl", run_id)] = tis
            return "failed"

        if err == "E-02":
            tis = [
                {"task_id": "extract_sales", "state": "success", "duration": 1.0, "try_number": 1},
                {"task_id": "validate_sales", "state": "success", "duration": 0.9, "try_number": 1},
                {"task_id": "transform_sales", "state": "success", "duration": 2.3, "try_number": 1},
                {"task_id": "load_sales", "state": "failed", "duration": 1.5, "try_number": try_number},
                {"task_id": "trigger_finance_report", "state": "upstream_failed", "duration": 0.0, "try_number": 0},
            ]
            self.logs_by_ti[("sales_etl", run_id, "load_sales", try_number)] = (
                "[2026-11-29T10:05:02Z] ERROR - [E-02] OperationalError: FATAL authentication failed for "
                "postgres://pipeverse_etl:SuperSecretProdPass2026!@warehouse-pg.internal:5432/pipeverse_dw "
                "Authorization=Bearer sk-live-pipeverse-998877665544332211"
            )
            self.tis_by_run[("sales_etl", run_id)] = tis
            return "failed"

        # Clean / fixed execution succeeds across all tasks
        tis = [
            {"task_id": "extract_sales", "state": "success", "duration": 1.1, "try_number": 1},
            {"task_id": "validate_sales", "state": "success", "duration": 0.7, "try_number": try_number},
            {"task_id": "transform_sales", "state": "success", "duration": 2.1, "try_number": max(1, try_number)},
            {"task_id": "load_sales", "state": "success", "duration": 1.4, "try_number": max(1, try_number)},
            {"task_id": "trigger_finance_report", "state": "success", "duration": 0.3, "try_number": max(1, try_number)},
        ]
        self.logs_by_ti[("sales_etl", run_id, "validate_sales", try_number)] = (
            "[2026-11-29T10:10:02Z] INFO - Validated 5 sales rows successfully (total_amount=4144.75 USD)."
        )
        self.tis_by_run[("sales_etl", run_id)] = tis
        return "success"

    def build_transport(self) -> httpx.MockTransport:
        def handler(request: httpx.Request) -> httpx.Response:
            path = request.url.path
            method = request.method

            if path == "/auth/token" and method == "POST":
                return httpx.Response(200, json={"access_token": "cluster-sim-jwt"})

            if path == "/api/v2/monitor/health":
                return httpx.Response(
                    200,
                    json={"metadatabase": {"status": "healthy"}, "scheduler": {"status": "healthy"}},
                )

            if path == "/api/v2/dags" and method == "GET":
                limit = int(request.url.params.get("limit", "100"))
                offset = int(request.url.params.get("offset", "0"))
                ordered = list(self.dags.values())
                page = ordered[offset : offset + limit]
                return httpx.Response(
                    200,
                    json={"dags": page, "total_entries": len(ordered)},
                )

            if path == "/api/v2/dagDependencies" and method == "GET":
                return httpx.Response(
                    200,
                    json={"nodes": self.dep_nodes, "edges": self.dep_edges},
                )

            # Match /api/v2/dags/{dag_id}...
            parts = [p for p in path.split("/") if p]
            if len(parts) >= 4 and parts[:3] == ["api", "v2", "dags"]:
                dag_id = parts[3]
                if dag_id not in self.dags:
                    return httpx.Response(404, json={"detail": f"DAG {dag_id} not found"})

                if len(parts) == 4 and method == "PATCH":
                    body = json.loads(request.content.decode("utf-8"))
                    self.dags[dag_id]["is_paused"] = bool(body.get("is_paused"))
                    return httpx.Response(200, json=self.dags[dag_id])

                if len(parts) == 5 and parts[4] in {"details", "tasks"} and method == "GET":
                    return httpx.Response(200, json={"tasks": self.tasks_by_dag.get(dag_id, [])})

                if len(parts) == 5 and parts[4] == "dagRuns":
                    if method == "GET":
                        return httpx.Response(200, json={"dag_runs": self.runs_by_dag.get(dag_id, [])})
                    if method == "POST":
                        body = json.loads(request.content.decode("utf-8"))
                        self._run_seq += 1
                        run_id = body.get("dag_run_id") or f"manual__run_{self._run_seq:03d}"
                        conf = body.get("conf") or {}
                        logical_date = body.get("logical_date") or datetime.now(timezone.utc).isoformat()
                        final_state = (
                            self._simulate_sales_etl_execution(run_id, conf, try_number=1)
                            if dag_id == "sales_etl"
                            else "success"
                        )
                        run_obj = {
                            "dag_run_id": run_id,
                            "state": final_state,
                            "logical_date": logical_date,
                            "start_date": logical_date,
                            "end_date": logical_date,
                            "conf": conf,
                            "run_type": "manual",
                        }
                        self.runs_by_dag.setdefault(dag_id, []).insert(0, run_obj)
                        return httpx.Response(200, json=run_obj)

                if len(parts) == 5 and parts[4] == "clearTaskInstances" and method == "POST":
                    body = json.loads(request.content.decode("utf-8"))
                    run_id = body["dag_run_id"]
                    runs = self.runs_by_dag.get(dag_id, [])
                    target_run = next((r for r in runs if r["dag_run_id"] == run_id), None)
                    if target_run is None:
                        return httpx.Response(404, json={"detail": "Run not found"})
                    if dag_id == "sales_etl":
                        new_state = self._simulate_sales_etl_execution(
                            run_id, target_run.get("conf", {}), try_number=2
                        )
                        target_run["state"] = new_state
                    return httpx.Response(
                        200,
                        json={"task_instances": [{"dag_id": dag_id, "dag_run_id": run_id}]},
                    )

                if len(parts) == 7 and parts[4] == "dagRuns" and parts[6] == "taskInstances":
                    run_id = parts[5]
                    return httpx.Response(
                        200,
                        json={"task_instances": self.tis_by_run.get((dag_id, run_id), [])},
                    )

                if len(parts) == 10 and parts[4] == "dagRuns" and parts[6] == "taskInstances" and parts[8] == "logs":
                    run_id = parts[5]
                    task_id = parts[7]
                    try_num = int(parts[9])
                    log_txt = self.logs_by_ti.get((dag_id, run_id, task_id, try_num), "")
                    return httpx.Response(
                        200,
                        headers={"Content-Type": "text/plain"},
                        text=log_txt,
                    )

            return httpx.Response(404, json={"detail": f"Unhandled {method} {path}"})

        return httpx.MockTransport(handler)


@pytest.fixture
def cluster_mock() -> StatefulAirflow3ClusterMock:
    return StatefulAirflow3ClusterMock(generated_count=32)


@pytest.fixture
async def migrated_session_factory(
    tmp_path: Path,
) -> AsyncGenerator[async_sessionmaker[AsyncSession], None]:
    backend_dir = REPO_ROOT / "backend"
    db_file = tmp_path / "e2e_platform.sqlite3"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    await asyncio.to_thread(command.upgrade, cfg, "head")

    engine = build_async_engine(db_url, echo=False)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        yield factory
    finally:
        await engine.dispose()


@pytest.fixture
def integration_settings() -> Settings:
    return Settings(
        AIRFLOW_BASE_URL="http://airflow-cluster-sim:8080",
        AIRFLOW_API_VERSION="v2",
        AIRFLOW_RATE_LIMIT_RPS=500.0,
        AIRFLOW_RETRY_BACKOFF_SEC=0.01,
    )
