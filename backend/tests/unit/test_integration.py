from __future__ import annotations

from datetime import timezone
import json
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings
from app.db.base import Base
from app.db.session import build_async_engine
from app.integration import (
    AdaptivePollingRegistry,
    AirflowAdapter,
    DataNormalizer,
    MetadataCollector,
    OperationalFetcher,
    parse_serialized_or_api_tasks,
)
from app.models import (
    DagDependencyModel,
    DagModel,
    DagRunModel,
    TaskInstanceModel,
    TaskModel,
)
from app.schemas.integration import (
    DagRunDTO,
    DependencyType,
    LogSourceStatus,
)


def _make_test_settings(**overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "AIRFLOW_BASE_URL": "http://airflow-test:8080",
        "AIRFLOW_API_VERSION": "v2",
        "AIRFLOW_ADMIN_USERNAME": "admin",
        "AIRFLOW_ADMIN_PASSWORD": "admin",
        "AIRFLOW_MAX_RETRIES": 2,
        "AIRFLOW_RETRY_BACKOFF_SEC": 0.01,
        "AIRFLOW_RATE_LIMIT_RPS": 1000.0,
        "AIRFLOW_LOG_MAX_BYTES": 1024,
        "AIRFLOW_LOG_TAIL_LINES": 10,
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_strict_pydantic_v2_rejects_invalid_types_and_normalizes_utc() -> None:
    # Strict mode rejects int where str or datetime is expected
    with pytest.raises(ValidationError):
        DagRunDTO(
            dag_id="sales_etl",
            run_id=12345,  # type: ignore[arg-type]
            state="running",
        )

    with pytest.raises(ValidationError):
        DagRunDTO(
            dag_id="sales_etl",
            run_id="run_1",
            state="running",
            logical_date=1700000000,  # type: ignore[arg-type]
        )

    dto = DagRunDTO(
        dag_id="sales_etl",
        run_id="run_1",
        state="success",
        logical_date="2026-11-25T19:00:00+07:00",  # type: ignore[arg-type]
    )
    assert dto.logical_date is not None
    assert dto.logical_date.tzinfo == timezone.utc
    assert dto.logical_date.hour == 12


def test_parse_serialized_dags_structure() -> None:
    serialized_payload = {
        "dag": {
            "__var": {
                "tasks": {
                    "extract_sales": {
                        "__var": {
                            "task_id": "extract_sales",
                            "_task_type": "PythonOperator",
                            "downstream_task_ids": ["validate_sales"],
                            "_task_group": "ingestion",
                        }
                    },
                    "validate_sales": {
                        "__var": {
                            "task_id": "validate_sales",
                            "_task_type": "PythonOperator",
                            "downstream_task_ids": [],
                            "_task_group": "validation",
                        }
                    },
                }
            }
        }
    }
    tasks = parse_serialized_or_api_tasks("sales_etl", serialized_payload)
    by_id = {t.task_id: t for t in tasks}
    assert by_id["extract_sales"].downstream_tasks == ["validate_sales"]
    assert by_id["validate_sales"].upstream_tasks == ["extract_sales"]
    assert by_id["validate_sales"].task_group == "validation"


@pytest.mark.asyncio
async def test_airflow_adapter_e2e_sync_logs_commands_and_normalizer(tmp_path: Path) -> None:
    state: dict[str, Any] = {"token_calls": 0, "transient_503_once": True}

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path

        if path == "/auth/token" and request.method == "POST":
            state["token_calls"] += 1
            return httpx.Response(200, json={"access_token": f"jwt-token-{state['token_calls']}"})

        if path == "/api/v2/monitor/health":
            return httpx.Response(
                200,
                json={
                    "metadatabase": {"status": "healthy"},
                    "scheduler": {"status": "healthy"},
                },
            )

        # Simulate transient 503 once to verify exponential retry resilience
        if path == "/api/v2/dags" and state["transient_503_once"]:
            state["transient_503_once"] = False
            return httpx.Response(503, text="Temporary gateway overload")

        if path == "/api/v2/dags" and request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "dags": [
                        {
                            "dag_id": "sales_etl",
                            "description": "Core sales pipeline",
                            "is_paused": False,
                            "timetable_summary": "@daily",
                            "tags": [{"name": "sales"}, {"name": "core-demo"}],
                            "owners": ["vinh"],
                            "next_dagrun_logical_date": "2026-11-26T00:00:00Z",
                        },
                        {
                            "dag_id": "finance_report",
                            "description": "Downstream finance mart",
                            "is_paused": False,
                            "timetable_summary": "DatasetTriggered",
                            "tags": [{"name": "finance"}],
                            "owners": ["vinh"],
                        },
                    ],
                    "total_entries": 2,
                },
            )

        if path in {"/api/v2/dags/sales_etl/details", "/api/v2/dags/sales_etl/tasks"}:
            return httpx.Response(
                200,
                json={
                    "tasks": [
                        {
                            "task_id": "extract_sales",
                            "_task_type": "PythonOperator",
                            "downstream_task_ids": ["validate_sales"],
                        },
                        {
                            "task_id": "validate_sales",
                            "_task_type": "PythonOperator",
                            "downstream_task_ids": ["load_sales"],
                        },
                        {
                            "task_id": "load_sales",
                            "_task_type": "TriggerDagRunOperator",
                            "downstream_task_ids": [],
                            "trigger_dag_id": "finance_report",
                        },
                    ]
                },
            )

        if path in {"/api/v2/dags/finance_report/details", "/api/v2/dags/finance_report/tasks"}:
            return httpx.Response(
                200,
                json={
                    "tasks": [
                        {
                            "task_id": "wait_sales",
                            "_task_type": "ExternalTaskSensor",
                            "downstream_task_ids": ["reconcile_ledger"],
                            "external_dag_id": "sales_etl",
                            "external_task_id": "load_sales",
                        },
                        {
                            "task_id": "reconcile_ledger",
                            "_task_type": "PythonOperator",
                            "downstream_task_ids": [],
                        },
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
                    ],
                    "edges": [
                        {
                            "source": "dag:sales_etl",
                            "target": "dataset:pipeverse://warehouse/clean_sales",
                        },
                        {
                            "source": "dataset:pipeverse://warehouse/clean_sales",
                            "target": "dag:finance_report",
                        },
                    ],
                },
            )

        if path == "/api/v2/dags/sales_etl/dagRuns" and request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "dag_runs": [
                        {
                            "dag_run_id": "manual__2026-11-25T10:00:00Z",
                            "state": "failed",
                            "logical_date": "2026-11-25T10:00:00Z",
                            "start_date": "2026-11-25T10:00:01Z",
                            "end_date": "2026-11-25T10:00:09Z",
                            "conf": {"inject_error": "E-01"},
                            "run_type": "manual",
                        }
                    ]
                },
            )

        if path == "/api/v2/dags/finance_report/dagRuns" and request.method == "GET":
            return httpx.Response(200, json={"dag_runs": []})

        if path == "/api/v2/dags/sales_etl/dagRuns/manual__2026-11-25T10:00:00Z/taskInstances":
            return httpx.Response(
                200,
                json={
                    "task_instances": [
                        {
                            "task_id": "extract_sales",
                            "state": "success",
                            "duration": 1.2,
                            "try_number": 1,
                        },
                        {
                            "task_id": "validate_sales",
                            "state": "failed",
                            "duration": 2.4,
                            "try_number": 1,
                        },
                    ]
                },
            )

        # Log scenarios: 1) normal JSON log, 2) huge log -> PARTIAL, 3) empty -> EMPTY, 4) 500 -> UNAVAILABLE
        if path.endswith("/taskInstances/validate_sales/logs/1"):
            return httpx.Response(
                200,
                headers={"Content-Type": "application/json"},
                content=json.dumps(
                    {
                        "content": [
                            {
                                "timestamp": "2026-11-25T10:00:05Z",
                                "level": "ERROR",
                                "event": "[E-01] Column 'amount' expected float, got 'invalid_str'",
                            }
                        ]
                    }
                ).encode("utf-8"),
            )

        if path.endswith("/taskInstances/validate_sales/logs/2"):
            big_lines = "\n".join(f"LINE-{i:04d} filler log content" for i in range(50))
            return httpx.Response(200, headers={"Content-Type": "text/plain"}, text=big_lines)

        if path.endswith("/taskInstances/validate_sales/logs/3"):
            return httpx.Response(200, headers={"Content-Type": "text/plain"}, text="   \n  ")

        if path.endswith("/taskInstances/validate_sales/logs/4"):
            return httpx.Response(500, text="Internal log storage failure")

        # Command endpoints
        if path == "/api/v2/dags/sales_etl/dagRuns" and request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            return httpx.Response(
                200,
                json={"dag_run_id": "manual__triggered_1", "conf": body.get("conf", {})},
            )

        if path == "/api/v2/dags/sales_etl" and request.method == "PATCH":
            return httpx.Response(200, json={"dag_id": "sales_etl", "is_paused": True})

        if path == "/api/v2/dags/sales_etl/clearTaskInstances" and request.method == "POST":
            return httpx.Response(200, json={"task_instances": [{"task_id": "validate_sales"}]})

        return httpx.Response(404, json={"detail": f"Unhandled {path}"})

    settings = _make_test_settings()
    transport = httpx.MockTransport(handler)

    db_file = tmp_path / "integration_sync.sqlite3"
    engine = build_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with AirflowAdapter(settings, transport=transport) as adapter:
        health = await adapter.check_health()
        assert health.is_healthy is True
        assert health.status == "healthy"

        collector = MetadataCollector(adapter)
        snapshot = await collector.collect_topology_snapshot()
        assert len(snapshot.dags) == 2
        assert len(snapshot.tasks) == 5

        dep_types = {d.type for d in snapshot.dependencies}
        assert dep_types == {
            DependencyType.DATASET,
            DependencyType.TRIGGER,
            DependencyType.SENSOR,
        }

        fetcher = OperationalFetcher(adapter)
        runs, tis = await fetcher.fetch_operational_batch(["sales_etl", "finance_report"])
        assert len(runs) == 1
        assert len(tis) == 2

        normalizer = DataNormalizer()
        async with session_factory() as session:
            await normalizer.upsert_topology(session, snapshot)
            await normalizer.upsert_operational_state(session, runs, tis)

        async with session_factory() as session:
            saved_dags = (await session.execute(select(DagModel))).scalars().all()
            saved_tasks = (await session.execute(select(TaskModel))).scalars().all()
            saved_deps = (await session.execute(select(DagDependencyModel))).scalars().all()
            saved_runs = (await session.execute(select(DagRunModel))).scalars().all()
            saved_tis = (await session.execute(select(TaskInstanceModel))).scalars().all()

            assert len(saved_dags) == 2
            assert len(saved_tasks) == 5
            assert len(saved_deps) == 3
            assert len(saved_runs) == 1
            assert len(saved_tis) == 2

        # Verify bounded log statuses: SUCCESS, PARTIAL, EMPTY, UNAVAILABLE
        log_ok = await fetcher.get_task_log("sales_etl", "manual__2026-11-25T10:00:00Z", "validate_sales", 1)
        assert log_ok.source_status == LogSourceStatus.SUCCESS
        assert "[E-01]" in log_ok.content

        log_partial = await fetcher.get_task_log("sales_etl", "manual__2026-11-25T10:00:00Z", "validate_sales", 2)
        assert log_partial.source_status == LogSourceStatus.PARTIAL
        assert log_partial.is_truncated is True
        assert "LINE-0049" in log_partial.content

        log_empty = await fetcher.get_task_log("sales_etl", "manual__2026-11-25T10:00:00Z", "validate_sales", 3)
        assert log_empty.source_status == LogSourceStatus.EMPTY

        log_unavail = await fetcher.get_task_log("sales_etl", "manual__2026-11-25T10:00:00Z", "validate_sales", 4)
        assert log_unavail.source_status == LogSourceStatus.UNAVAILABLE

        # Verify Command Execution wrappers
        trig_res = await adapter.trigger_dag("sales_etl", conf={"inject_error": "E-01"})
        assert trig_res.accepted is True
        assert trig_res.run_id == "manual__triggered_1"

        pause_res = await adapter.pause_dag("sales_etl", True)
        assert pause_res.accepted is True
        assert pause_res.command == "PAUSE_DAG"

        clear_res = await adapter.clear_task_instance(
            "sales_etl", "manual__2026-11-25T10:00:00Z", "validate_sales"
        )
        assert clear_res.accepted is True
        assert clear_res.command == "CLEAR_TASK_INSTANCE"

    # Verify AdaptivePollingRegistry tiers
    registry = AdaptivePollingRegistry(active_interval_sec=3.0, idle_interval_sec=45.0)
    registry.mark_dag_activity("sales_etl", ["running"])
    registry.mark_dag_activity("finance_report", ["success"])
    registry.record_polled(["sales_etl", "finance_report"], now=100.0)

    assert registry.due_dags(["sales_etl", "finance_report"], now=104.0) == ["sales_etl"]
    assert registry.due_dags(["sales_etl", "finance_report"], now=146.0) == [
        "sales_etl",
        "finance_report",
    ]

    await engine.dispose()
