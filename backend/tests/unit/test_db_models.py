from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.base import Base
from app.db.session import build_async_engine
from app.models import (
    DagDependencyModel,
    DagModel,
    DagRunModel,
    TaskInstanceModel,
    TaskModel,
)


@pytest.mark.asyncio
async def test_core_schema_constraints_and_utc_normalization(tmp_path: Path) -> None:
    db_file = tmp_path / "test_platform.sqlite3"
    engine = build_async_engine(f"sqlite+aiosqlite:///{db_file}", echo=False)

    async with engine.begin() as conn:
        await conn.execute(text("PRAGMA foreign_keys=ON"))
        await conn.run_sync(Base.metadata.create_all)

        table_names = await conn.run_sync(lambda sync_conn: set(inspect(sync_conn).get_table_names()))
        assert {"dags", "tasks", "dag_runs", "task_instances", "dag_dependencies"}.issubset(table_names)

        # Ensure 'tasks' table does NOT store runtime 'state'
        task_cols = await conn.run_sync(
            lambda sync_conn: {c["name"] for c in inspect(sync_conn).get_columns("tasks")}
        )
        assert "state" not in task_cols
        assert {"dag_id", "task_id", "operator_type", "upstream_tasks", "downstream_tasks", "metadata"} == task_cols

        # Ensure required indexes exist on task_instances
        ti_indexes = await conn.run_sync(
            lambda sync_conn: {idx["name"] for idx in inspect(sync_conn).get_indexes("task_instances")}
        )
        assert "ix_task_instances_dag_id_run_id" in ti_indexes
        assert "ix_task_instances_dag_id_state" in ti_indexes

    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    # Naive and non-UTC timestamps must normalize to UTC
    tz_ict = timezone(timedelta(hours=7))
    local_dt = datetime(2026, 11, 25, 19, 0, 0, tzinfo=tz_ict)

    async with session_factory() as session:
        async with session.begin():
            await session.execute(text("PRAGMA foreign_keys=ON"))
            dag = DagModel(
                dag_id="sales_etl",
                description="Main Sales ETL Pipeline",
                is_paused=False,
                schedule="@daily",
                tags=["sales", "core-demo"],
                owner="data-eng",
                group="sales",
                last_run=local_dt,
            )
            task = TaskModel(
                dag_id="sales_etl",
                task_id="validate_sales",
                operator_type="PythonOperator",
                upstream_tasks=["extract_sales"],
                downstream_tasks=["transform_sales"],
                task_metadata={"task_group": "validation"},
            )
            run = DagRunModel(
                dag_id="sales_etl",
                run_id="manual__2026-11-25T12:00:00+00:00",
                state="failed",
                logical_date=local_dt,
                conf={"inject_error": "E-01"},
                triggered_by="operator",
            )
            ti = TaskInstanceModel(
                dag_id="sales_etl",
                run_id="manual__2026-11-25T12:00:00+00:00",
                task_id="validate_sales",
                state="failed",
                duration=3.45,
                try_number=1,
                log_reference="/api/v2/dags/sales_etl/dagRuns/manual__2026-11-25T12:00:00+00:00/taskInstances/validate_sales/logs/1",
            )
            dep = DagDependencyModel(
                source_dag_id="sales_etl",
                target_dag_id="finance_report",
                type="dataset",
                via="pipeverse://warehouse/clean_sales",
            )
            session.add_all([dag, task, run, ti, dep])

    async with session_factory() as session:
        saved_dag = await session.get(DagModel, "sales_etl")
        assert saved_dag is not None
        assert saved_dag.last_run is not None
        assert saved_dag.last_run.utcoffset() == timedelta(0) or saved_dag.last_run.hour == 12

        saved_ti = (
            await session.execute(
                select(TaskInstanceModel).where(
                    TaskInstanceModel.dag_id == "sales_etl",
                    TaskInstanceModel.task_id == "validate_sales",
                )
            )
        ).scalar_one()
        assert saved_ti.state == "failed"
        assert saved_ti.try_number == 1

    # Verify CheckConstraint rejects invalid dependency type
    async with session_factory() as session:
        session.add(
            DagDependencyModel(
                source_dag_id="sales_etl",
                target_dag_id="bad_target",
                type="invalid_type",
                via="none",
            )
        )
        with pytest.raises(IntegrityError):
            await session.commit()

    await engine.dispose()


def test_alembic_upgrade_and_downgrade(tmp_path: Path) -> None:
    backend_dir = Path(__file__).resolve().parents[2]
    db_file = tmp_path / "alembic_test.sqlite3"

    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file}")

    command.upgrade(cfg, "head")
    assert db_file.exists()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
