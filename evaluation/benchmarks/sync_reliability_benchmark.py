"""
Pipeverse — Performance & Reliability Benchmark Suite (ClickUp Task Due 24/01/2027).

Evaluates:
  1. Scale Synchronization Latency (`p50`, `p95`, `p99`) across 50 DAGs (250 tasks,
     10 concurrently active DAGs emitting state transitions) against SLA `p95 <= 5000 ms`.
  2. Fault-Injection & Resilience (401 JWT expiry recovery, 503/429 backoff retry,
     ReadTimeout defensive degradation, and 1.5 MB oversized log stream memory bounding).

Usage:
  python evaluation/benchmarks/sync_reliability_benchmark.py
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import statistics
import sys
import tempfile
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
AIRFLOW_DIR = REPO_ROOT / "airflow"
for p in (str(REPO_ROOT), str(BACKEND_DIR), str(AIRFLOW_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import httpx  # noqa: E402
from sqlalchemy.ext.asyncio import async_sessionmaker  # noqa: E402

from airflow.generator.dag_factory import build_mesh_blueprints  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import build_async_engine  # noqa: E402
from app.integration import AirflowAdapter, IntegrationFacade  # noqa: E402
from app.schemas.integration import LogSourceStatus  # noqa: E402

DEFAULT_REPORT_PATH = REPO_ROOT / "evaluation" / "results" / "de_sync_benchmark_report.json"


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return sorted_vals[int(k)]
    return sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)


async def run_50_dag_sync_benchmark(iterations: int = 12) -> dict[str, Any]:
    blueprints, cross_edges = build_mesh_blueprints(count=50)
    active_dag_ids = {bp.dag_id for bp in blueprints[:10]}
    cycle_counter = {"tick": 0}

    def scale_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/auth/token":
            return httpx.Response(200, json={"access_token": "bench-jwt"})
        if path == "/api/v2/dags":
            limit = int(request.url.params.get("limit", "100"))
            offset = int(request.url.params.get("offset", "0"))
            dags_json = [
                {
                    "dag_id": bp.dag_id,
                    "description": bp.description,
                    "is_paused": False,
                    "timetable_summary": bp.schedule,
                    "tags": [{"name": t} for t in bp.tags],
                    "owners": [f"{bp.group}-team"],
                }
                for bp in blueprints[offset : offset + limit]
            ]
            return httpx.Response(200, json={"dags": dags_json, "total_entries": 50})
        if path == "/api/v2/dagDependencies":
            nodes = []
            edges = []
            for e in cross_edges:
                if e.dep_type == "dataset":
                    nodes.extend(
                        [
                            {"id": f"dag:{e.source_dag_id}", "type": "dag"},
                            {"id": f"dataset:{e.via}", "type": "dataset"},
                            {"id": f"dag:{e.target_dag_id}", "type": "dag"},
                        ]
                    )
                    edges.append({"source": f"dag:{e.source_dag_id}", "target": f"dataset:{e.via}"})
                    edges.append({"source": f"dataset:{e.via}", "target": f"dag:{e.target_dag_id}"})
            return httpx.Response(200, json={"nodes": nodes, "edges": edges})

        parts = [p for p in path.split("/") if p]
        if len(parts) >= 5 and parts[:3] == ["api", "v2", "dags"]:
            dag_id = parts[3]
            if parts[4] in {"details", "tasks"}:
                bp = next(b for b in blueprints if b.dag_id == dag_id)
                return httpx.Response(
                    200,
                    json={
                        "tasks": [
                            {
                                "task_id": t["task_id"],
                                "_task_type": "PythonOperator",
                                "downstream_task_ids": t["downstream"],
                            }
                            for t in bp.tasks
                        ]
                    },
                )
            if len(parts) == 5 and parts[4] == "dagRuns":
                if dag_id not in active_dag_ids:
                    return httpx.Response(200, json={"dag_runs": []})
                state = "running" if cycle_counter["tick"] % 2 == 0 else "success"
                return httpx.Response(
                    200,
                    json={
                        "dag_runs": [
                            {
                                "dag_run_id": "scheduled__2026-11-29T00:00:00Z",
                                "state": state,
                                "logical_date": "2026-11-29T00:00:00Z",
                                "run_type": "scheduled",
                            }
                        ]
                    },
                )
            if len(parts) == 7 and parts[6] == "taskInstances":
                ti_state = "running" if cycle_counter["tick"] % 2 == 0 else "success"
                return httpx.Response(
                    200,
                    json={
                        "task_instances": [
                            {
                                "task_id": f"task_{i}",
                                "state": ti_state,
                                "duration": 1.25 * (i + 1),
                                "try_number": 1,
                            }
                            for i in range(5)
                        ]
                    },
                )
        return httpx.Response(404)

    with tempfile.TemporaryDirectory() as tmp_dir:
        db_path = Path(tmp_dir) / "bench_50_dags.sqlite3"
        engine = build_async_engine(f"sqlite+aiosqlite:///{db_path}", echo=False)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        session_factory = async_sessionmaker(engine, expire_on_commit=False)

        settings = Settings(
            AIRFLOW_BASE_URL="http://airflow-bench:8080",
            AIRFLOW_RATE_LIMIT_RPS=2000.0,
            AIRFLOW_RETRY_BACKOFF_SEC=0.01,
        )
        adapter = AirflowAdapter(settings, transport=httpx.MockTransport(scale_handler))
        facade = IntegrationFacade(
            adapter=adapter,
            session_factory=session_factory,
            settings=settings,
            active_poll_sec=3.0,
            idle_poll_sec=45.0,
        )

        try:
            t_topo0 = time.perf_counter()
            topo = await facade.sync_topology_once()
            topology_sync_ms = round((time.perf_counter() - t_topo0) * 1000.0, 2)

            # Initial full poll seeds active vs idle tiers
            await facade.sync_operational_once(force_all=True, now_monotonic=0.0)

            cycle_latencies_ms: list[float] = []
            total_deltas = 0
            sim_clock = 5.0

            for step in range(iterations):
                cycle_counter["tick"] = step + 1
                t0 = time.perf_counter()
                deltas = await facade.sync_operational_once(
                    force_all=False, runs_per_dag=1, now_monotonic=sim_clock
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                cycle_latencies_ms.append(elapsed_ms)
                total_deltas += len(deltas)
                sim_clock += 3.5

            sorted_lat = sorted(cycle_latencies_ms)
            p50 = round(_percentile(sorted_lat, 50), 2)
            p95 = round(_percentile(sorted_lat, 95), 2)
            p99 = round(_percentile(sorted_lat, 99), 2)

            return {
                "dag_count": len(topo.dags),
                "task_count": len(topo.tasks),
                "active_dag_count": len(active_dag_ids),
                "iterations": iterations,
                "topology_initial_sync_ms": topology_sync_ms,
                "operational_sync_min_ms": round(sorted_lat[0], 2),
                "operational_sync_mean_ms": round(statistics.mean(sorted_lat), 2),
                "operational_sync_p50_ms": p50,
                "operational_sync_p95_ms": p95,
                "operational_sync_p99_ms": p99,
                "operational_sync_max_ms": round(sorted_lat[-1], 2),
                "sla_target_p95_ms": 5000.0,
                "sla_passed": p95 <= 5000.0,
                "total_delta_events_emitted": total_deltas,
            }
        finally:
            await facade.aclose()
            await engine.dispose()


async def run_fault_injection_suite() -> dict[str, Any]:
    counters = {"auth_calls": 0, "dags_calls": 0}
    oversized_log = "\n".join(
        f"[2026-11-29T10:00:00Z] INFO - Padding log line {i:06d} {'X' * 60}"
        for i in range(20_000)
    ) + "\n[2026-11-29T10:00:59Z] ERROR - Final Root Cause Exception at tail!"

    def chaos_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/auth/token":
            counters["auth_calls"] += 1
            return httpx.Response(200, json={"access_token": f"jwt-v{counters['auth_calls']}"})

        if path == "/api/v2/dags":
            counters["dags_calls"] += 1
            # 1st call: 401 expired token -> triggers refresh
            if counters["dags_calls"] == 1:
                return httpx.Response(401, json={"detail": "Token expired"})
            # 2nd call: 429 rate limited -> triggers Retry-After backoff
            if counters["dags_calls"] == 2:
                return httpx.Response(429, headers={"Retry-After": "0.01"}, text="Rate limit")
            # 3rd call: 503 transient gateway failure -> triggers retry
            if counters["dags_calls"] == 3:
                return httpx.Response(503, text="Service unavailable")
            return httpx.Response(
                200,
                json={
                    "dags": [{"dag_id": "resilient_dag", "tags": [{"name": "ops"}], "owners": ["de"]}],
                    "total_entries": 1,
                },
            )

        if path == "/api/v2/monitor/health":
            raise httpx.ReadTimeout("Simulated network timeout on health endpoint")

        if path.endswith("/logs/1"):
            return httpx.Response(200, headers={"Content-Type": "text/plain"}, text=oversized_log)

        if path.endswith("/logs/2"):
            raise httpx.ConnectError("Simulated connection reset during log pull")

        return httpx.Response(404)

    settings = Settings(
        AIRFLOW_BASE_URL="http://airflow-chaos:8080",
        AIRFLOW_MAX_RETRIES=3,
        AIRFLOW_RETRY_BACKOFF_SEC=0.01,
        AIRFLOW_RATE_LIMIT_RPS=1000.0,
        AIRFLOW_LOG_MAX_BYTES=512_000,
        AIRFLOW_LOG_TAIL_LINES=500,
    )

    async with AirflowAdapter(settings, transport=httpx.MockTransport(chaos_handler)) as adapter:
        # 1. Recover seamlessly from 401 -> 429 -> 503 chain
        dags = await adapter.fetch_dags()
        recovered_dags = len(dags) == 1 and counters["auth_calls"] == 2

        # 2. Defensive health degradation on ReadTimeout (no crash)
        health = await adapter.check_health()
        graceful_timeout_health = health.is_healthy is False and health.status == "unreachable"

        # 3. Oversized ~1.8 MB log stream bounded cleanly preserving tail root-cause
        big_log = await adapter.get_task_log("resilient_dag", "run_1", "task_a", 1)
        bounded_oversized_ok = (
            big_log.source_status == LogSourceStatus.PARTIAL
            and big_log.byte_length <= 512_000
            and "Final Root Cause Exception at tail!" in big_log.content
        )

        # 4. Connection reset during log pull returns UNAVAILABLE safely
        broken_log = await adapter.get_task_log("resilient_dag", "run_1", "task_a", 2)
        graceful_log_error = broken_log.source_status == LogSourceStatus.UNAVAILABLE

    all_passed = all(
        [recovered_dags, graceful_timeout_health, bounded_oversized_ok, graceful_log_error]
    )
    return {
        "jwt_401_and_429_503_recovery": recovered_dags,
        "read_timeout_defensive_health": graceful_timeout_health,
        "oversized_1_8mb_log_bounded_tail_preserved": bounded_oversized_ok,
        "connect_error_log_unavailable_fallback": graceful_log_error,
        "all_passed": all_passed,
    }


async def run_full_evaluation(output_path: Path = DEFAULT_REPORT_PATH) -> dict[str, Any]:
    scale_metrics = await run_50_dag_sync_benchmark(iterations=12)
    reliability_metrics = await run_fault_injection_suite()
    report = {
        "evaluated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "scale_benchmark_50_dags": scale_metrics,
        "chaos_reliability_suite": reliability_metrics,
        "overall_passed": bool(scale_metrics["sla_passed"] and reliability_metrics["all_passed"]),
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    report = asyncio.run(run_full_evaluation())
    print(json.dumps(report, indent=2))
    if not report["overall_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
