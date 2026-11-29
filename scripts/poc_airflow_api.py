"""
Pipeverse — Airflow 3.x REST API v2 Proof of Concept (PoC) Runner.

Verifies all 8 core integration capabilities required in Week 1–2:
  1. JWT Service Account Auth (`POST /auth/token`)
  2. Airflow Health Check & Latency (`GET /api/v2/monitor/health`)
  3. DAG Discovery (`GET /api/v2/dags`)
  4. Task & Intra-DAG Graph Discovery (`GET /api/v2/dags/{dag_id}/details` & `/tasks`)
  5. Cross-DAG Dependency Discovery (`GET /api/v2/dagDependencies`)
  6. Operational Runs & Task Instances (`GET .../dagRuns` & `.../taskInstances`)
  7. Control Commands (`trigger_dag`, `pause_dag`, `clear_task_instance`)
  8. On-Demand Bounded Log Pull (`get_task_log`)

Usage:
  python scripts/poc_airflow_api.py --mode mock
  python scripts/poc_airflow_api.py --mode live --base-url http://localhost:8080
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import sys
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import httpx  # noqa: E402

from app.core.config import Settings, get_settings  # noqa: E402
from app.integration.airflow_adapter import AirflowAdapter  # noqa: E402


def build_poc_mock_transport() -> httpx.MockTransport:
    """In-memory simulation of an Apache Airflow 3.3 API Server (`/api/v2`)."""
    paused_state = {"sales_etl": False}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        method = request.method

        if path == "/auth/token" and method == "POST":
            return httpx.Response(200, json={"access_token": "poc-airflow3-jwt-token"})

        if path == "/api/v2/monitor/health":
            return httpx.Response(
                200,
                json={
                    "metadatabase": {"status": "healthy"},
                    "scheduler": {"status": "healthy", "latest_scheduler_heartbeat": "2026-11-27T03:45:00Z"},
                    "dag_processor": {"status": "healthy"},
                },
            )

        if path == "/api/v2/dags" and method == "GET":
            return httpx.Response(
                200,
                json={
                    "dags": [
                        {
                            "dag_id": "sales_etl",
                            "description": "Core Sales ETL pipeline (E-01..E-04)",
                            "is_paused": paused_state["sales_etl"],
                            "timetable_summary": "0 */6 * * *",
                            "tags": [{"name": "sales"}, {"name": "core-demo"}, {"name": "p0"}],
                            "owners": ["pipeverse-de"],
                            "next_dagrun_logical_date": "2026-11-27T06:00:00Z",
                        },
                        {
                            "dag_id": "finance_report",
                            "description": "Financial reconciliation downstream mart",
                            "is_paused": False,
                            "timetable_summary": "AssetTriggered",
                            "tags": [{"name": "finance"}, {"name": "core-demo"}],
                            "owners": ["pipeverse-de"],
                        },
                        {
                            "dag_id": "reporting_dashboard",
                            "description": "Executive 3D KPI aggregation",
                            "is_paused": False,
                            "timetable_summary": "AssetTriggered",
                            "tags": [{"name": "reporting"}, {"name": "core-demo"}],
                            "owners": ["pipeverse-de"],
                        },
                    ],
                    "total_entries": 3,
                },
            )

        if path in {"/api/v2/dags/sales_etl/details", "/api/v2/dags/sales_etl/tasks"}:
            return httpx.Response(
                200,
                json={
                    "tasks": [
                        {"task_id": "extract_sales", "_task_type": "PythonOperator", "downstream_task_ids": ["validate_sales"]},
                        {"task_id": "validate_sales", "_task_type": "PythonOperator", "downstream_task_ids": ["transform_sales"]},
                        {"task_id": "transform_sales", "_task_type": "PythonOperator", "downstream_task_ids": ["load_sales"]},
                        {"task_id": "load_sales", "_task_type": "PythonOperator", "downstream_task_ids": ["trigger_finance_report"], "outlets": [{"uri": "pipeverse://warehouse/clean_sales"}]},
                        {"task_id": "trigger_finance_report", "_task_type": "TriggerDagRunOperator", "downstream_task_ids": [], "trigger_dag_id": "finance_report"},
                    ]
                },
            )

        if path in {"/api/v2/dags/finance_report/details", "/api/v2/dags/finance_report/tasks"}:
            return httpx.Response(
                200,
                json={
                    "tasks": [
                        {"task_id": "wait_sales_settlement", "_task_type": "ExternalTaskSensor", "downstream_task_ids": ["reconcile_ledger"], "external_dag_id": "sales_etl", "external_task_id": "load_sales"},
                        {"task_id": "reconcile_ledger", "_task_type": "PythonOperator", "downstream_task_ids": ["publish_finance_statement"]},
                        {"task_id": "publish_finance_statement", "_task_type": "PythonOperator", "downstream_task_ids": [], "outlets": [{"uri": "pipeverse://mart/finance_summary"}]},
                    ]
                },
            )

        if path in {"/api/v2/dags/reporting_dashboard/details", "/api/v2/dags/reporting_dashboard/tasks"}:
            return httpx.Response(
                200,
                json={
                    "tasks": [
                        {"task_id": "aggregate_exec_kpis", "_task_type": "PythonOperator", "downstream_task_ids": ["refresh_bi_cache"]},
                        {"task_id": "refresh_bi_cache", "_task_type": "PythonOperator", "downstream_task_ids": []},
                    ]
                },
            )

        if path == "/api/v2/dagDependencies":
            return httpx.Response(
                200,
                json={
                    "nodes": [
                        {"id": "dag:sales_etl", "type": "dag"},
                        {"id": "dataset:pipeverse://warehouse/clean_sales", "type": "dataset"},
                        {"id": "dag:finance_report", "type": "dag"},
                        {"id": "dataset:pipeverse://mart/finance_summary", "type": "dataset"},
                        {"id": "dag:reporting_dashboard", "type": "dag"},
                    ],
                    "edges": [
                        {"source": "dag:sales_etl", "target": "dataset:pipeverse://warehouse/clean_sales"},
                        {"source": "dataset:pipeverse://warehouse/clean_sales", "target": "dag:finance_report"},
                        {"source": "dataset:pipeverse://warehouse/clean_sales", "target": "dag:reporting_dashboard"},
                        {"source": "dag:finance_report", "target": "dataset:pipeverse://mart/finance_summary"},
                        {"source": "dataset:pipeverse://mart/finance_summary", "target": "dag:reporting_dashboard"},
                    ],
                },
            )

        if path == "/api/v2/dags/sales_etl/dagRuns" and method == "GET":
            return httpx.Response(
                200,
                json={
                    "dag_runs": [
                        {
                            "dag_run_id": "manual__2026-11-27T03:30:00Z",
                            "state": "failed",
                            "logical_date": "2026-11-27T03:30:00Z",
                            "start_date": "2026-11-27T03:30:01Z",
                            "end_date": "2026-11-27T03:30:08Z",
                            "conf": {"inject_error": "E-01"},
                            "run_type": "manual",
                        }
                    ]
                },
            )

        if path.startswith("/api/v2/dags/") and path.endswith("/dagRuns") and method == "GET":
            return httpx.Response(200, json={"dag_runs": []})

        if path == "/api/v2/dags/sales_etl/dagRuns/manual__2026-11-27T03:30:00Z/taskInstances":
            return httpx.Response(
                200,
                json={
                    "task_instances": [
                        {"task_id": "extract_sales", "state": "success", "duration": 1.1, "try_number": 1},
                        {"task_id": "validate_sales", "state": "failed", "duration": 0.9, "try_number": 1},
                        {"task_id": "transform_sales", "state": "upstream_failed", "duration": 0.0, "try_number": 0},
                    ]
                },
            )

        if path.endswith("/taskInstances/validate_sales/logs/1"):
            return httpx.Response(
                200,
                headers={"Content-Type": "application/json"},
                content=json.dumps(
                    {
                        "content": [
                            {"timestamp": "2026-11-27T03:30:05Z", "level": "INFO", "event": "Reading sales_orders.csv (5 rows)..."},
                            {
                                "timestamp": "2026-11-27T03:30:07Z",
                                "level": "ERROR",
                                "event": "[E-01] SchemaValidationError in sales_orders.csv at line 5 (order_id=ORD-2026-0042): Column 'amount' expected numeric float64, got invalid string value 'twelve_hundred_usd'.",
                            },
                        ]
                    }
                ).encode("utf-8"),
            )

        if path == "/api/v2/dags/sales_etl/dagRuns" and method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={
                    "dag_run_id": "manual__poc_triggered_run",
                    "logical_date": body.get("logical_date"),
                    "conf": body.get("conf", {}),
                    "state": "queued",
                },
            )

        if path == "/api/v2/dags/sales_etl" and method == "PATCH":
            body = json.loads(request.content.decode("utf-8"))
            paused_state["sales_etl"] = bool(body.get("is_paused"))
            return httpx.Response(200, json={"dag_id": "sales_etl", "is_paused": paused_state["sales_etl"]})

        if path == "/api/v2/dags/sales_etl/clearTaskInstances" and method == "POST":
            return httpx.Response(
                200,
                json={"task_instances": [{"dag_id": "sales_etl", "task_id": "validate_sales", "dag_run_id": "manual__2026-11-27T03:30:00Z"}]},
            )

        return httpx.Response(404, json={"detail": f"Unhandled PoC route: {method} {path}"})

    return httpx.MockTransport(handler)


async def run_poc(mode: str = "mock", base_url: str | None = None, target_dag: str = "sales_etl") -> dict[str, Any]:
    base_settings = get_settings()
    if mode == "mock":
        settings = Settings(
            AIRFLOW_BASE_URL="http://airflow-poc-mock:8080",
            AIRFLOW_API_VERSION="v2",
            AIRFLOW_RATE_LIMIT_RPS=100.0,
        )
        transport: httpx.AsyncBaseTransport | None = build_poc_mock_transport()
    else:
        settings = (
            base_settings
            if not base_url
            else Settings(**{**base_settings.model_dump(by_alias=True), "AIRFLOW_BASE_URL": base_url})
        )
        transport = None

    report: dict[str, Any] = {"mode": mode, "checks": []}

    def _record(step: str, passed: bool, detail: str, elapsed_ms: float) -> None:
        report["checks"].append(
            {"step": step, "passed": passed, "latency_ms": round(elapsed_ms, 2), "detail": detail}
        )

    async with AirflowAdapter(settings, transport=transport) as adapter:
        # 1. Health Check
        t0 = time.perf_counter()
        health = await adapter.check_health()
        _record(
            "1. Health Check (/api/v2/monitor/health)",
            health.is_healthy,
            f"status={health.status}, api={health.api_version}",
            (time.perf_counter() - t0) * 1000,
        )
        if not health.is_healthy and mode == "live":
            report["all_passed"] = False
            return report

        # 2. Topology Snapshot (DAG Discovery + Task Discovery + Cross-DAG Dependency Discovery)
        t0 = time.perf_counter()
        dags = await adapter.fetch_dags(only_active=True)
        tasks_by_dag = {
            d.dag_id: await adapter.fetch_serialized_dag_tasks(d.dag_id) for d in dags
        }
        all_tasks = [t for t_list in tasks_by_dag.values() for t in t_list]
        dependencies = await adapter.fetch_dag_dependencies(tasks_by_dag=tasks_by_dag)
        dep_summary = sorted({d.type.value for d in dependencies})
        _record(
            "2. Metadata Discovery (DAGs, Tasks, Cross-DAG Dependencies)",
            len(dags) > 0 and len(all_tasks) > 0,
            f"dags={len(dags)}, tasks={len(all_tasks)}, cross_dag_edges={len(dependencies)} (types={dep_summary})",
            (time.perf_counter() - t0) * 1000,
        )

        chosen_dag = (
            target_dag
            if any(d.dag_id == target_dag for d in dags)
            else dags[0].dag_id
        )

        # 3. Pause & Unpause Command
        t0 = time.perf_counter()
        pause_res = await adapter.pause_dag(chosen_dag, True)
        unpause_res = await adapter.pause_dag(chosen_dag, False)
        _record(
            "3. Control Command: Pause & Unpause DAG",
            pause_res.accepted and unpause_res.accepted,
            f"pause={pause_res.accepted}, unpause={unpause_res.accepted}",
            (time.perf_counter() - t0) * 1000,
        )

        # 4. Trigger DAG Command (with E-01 error probe so task log has rich evidence)
        t0 = time.perf_counter()
        trig_res = await adapter.trigger_dag(chosen_dag, conf={"inject_error": "E-01", "poc_probe": True})
        _record(
            "4. Control Command: Trigger DAG Run",
            trig_res.accepted,
            f"accepted={trig_res.accepted}, run_id={trig_res.run_id}",
            (time.perf_counter() - t0) * 1000,
        )

        # 5. Operational State Collection (poll briefly in live mode so LocalExecutor executes tasks)
        t0 = time.perf_counter()
        runs = await adapter.fetch_dag_runs(chosen_dag, limit=5)
        tis = [
            ti
            for r in runs
            for ti in await adapter.fetch_task_instances(chosen_dag, r.run_id)
        ]
        if mode == "live" and trig_res.run_id:
            for _ in range(12):
                target_tis = [ti for ti in tis if ti.run_id == trig_res.run_id]
                if any(ti.state in {"failed", "success"} and ti.try_number >= 1 for ti in target_tis):
                    break
                await asyncio.sleep(2.0)
                runs = await adapter.fetch_dag_runs(chosen_dag, limit=5)
                tis = [
                    ti
                    for r in runs
                    for ti in await adapter.fetch_task_instances(chosen_dag, r.run_id)
                ]
        _record(
            "5. Operational State Collection (dagRuns & taskInstances)",
            len(runs) > 0 and len(tis) > 0,
            f"dag={chosen_dag}, runs_fetched={len(runs)}, task_instances_fetched={len(tis)}",
            (time.perf_counter() - t0) * 1000,
        )

        # 6. On-Demand Bounded Log Retrieval
        if runs and tis:
            executed_tis = [ti for ti in tis if ti.try_number >= 1 and ti.state in {"failed", "success", "running"}]
            sample_ti = next((ti for ti in executed_tis if ti.state == "failed"), executed_tis[0] if executed_tis else tis[0])
            t0 = time.perf_counter()
            log_payload = await adapter.get_task_log(
                chosen_dag, sample_ti.run_id, sample_ti.task_id, max(1, sample_ti.try_number)
            )
            _record(
                "6. On-Demand Bounded Log Pull (get_task_log)",
                log_payload.source_status.value in {"SUCCESS", "PARTIAL", "EMPTY"},
                f"task={sample_ti.task_id}, source_status={log_payload.source_status.value}, bytes={log_payload.byte_length}",
                (time.perf_counter() - t0) * 1000,
            )

            # 7. Clear / Retry Task Instance Command
            t0 = time.perf_counter()
            clear_res = await adapter.clear_task_instance(
                chosen_dag, sample_ti.run_id, sample_ti.task_id
            )
            _record(
                "7. Control Command: Clear / Retry Task Instance",
                clear_res.accepted,
                f"accepted={clear_res.accepted}, task={sample_ti.task_id}",
                (time.perf_counter() - t0) * 1000,
            )

    report["all_passed"] = all(c["passed"] for c in report["checks"])
    return report


def _print_report(report: dict[str, Any]) -> None:
    print(f"\n=== PIPEVERSE AIRFLOW 3.x REST API PoC REPORT (mode={report['mode']}) ===")
    for item in report["checks"]:
        badge = "[PASS]" if item["passed"] else "[FAIL]"
        print(f"  {badge} {item['step']} ({item['latency_ms']:.2f} ms) -> {item['detail']}")
    overall = "ALL CHECKS PASSED" if report.get("all_passed") else "SOME CHECKS FAILED"
    print(f"=== RESULT: {overall} ===\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Pipeverse Airflow 3 REST API PoC")
    parser.add_argument(
        "--mode",
        choices=("mock", "live"),
        default="mock",
        help="Use 'live' against a running Docker Airflow 3 instance or 'mock' for self-contained verification",
    )
    parser.add_argument("--base-url", default=None, help="Override AIRFLOW_BASE_URL in live mode")
    parser.add_argument("--dag-id", default="sales_etl", help="Target DAG ID for command tests")
    args = parser.parse_args()

    result = asyncio.run(run_poc(mode=args.mode, base_url=args.base_url, target_dag=args.dag_id))
    _print_report(result)
    if not result.get("all_passed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
