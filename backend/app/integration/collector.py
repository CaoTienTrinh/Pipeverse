from __future__ import annotations

import asyncio
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import ensure_utc, utc_now
from app.integration.base import AbstractOrchestratorAdapter, IntegrationError
from app.models.pipeline import (
    DagDependencyModel,
    DagModel,
    DagRunModel,
    TaskInstanceModel,
    TaskModel,
)
from app.schemas.integration import (
    DagDependencyDTO,
    DagMetadataDTO,
    DagRunDTO,
    TaskInstanceDTO,
    TaskLogPayload,
    TaskMetadataDTO,
    TopologySnapshotDTO,
)


class MetadataCollector:
    """
    Collects static DAG metadata, serialized task graphs, and cross-DAG dependencies
    from Airflow via AirflowAdapter with bounded concurrency.
    """

    def __init__(
        self,
        adapter: AbstractOrchestratorAdapter,
        *,
        max_concurrency: int = 5,
    ) -> None:
        self._adapter = adapter
        self._semaphore = asyncio.Semaphore(max(1, max_concurrency))

    async def collect_topology_snapshot(
        self, *, only_active: bool = True
    ) -> TopologySnapshotDTO:
        dags = await self._adapter.fetch_dags(only_active=only_active)
        tasks_by_dag: dict[str, list[TaskMetadataDTO]] = {}

        async def _pull_tasks(dag: DagMetadataDTO) -> None:
            async with self._semaphore:
                if hasattr(self._adapter, "fetch_serialized_dag_tasks"):
                    tasks = await getattr(self._adapter, "fetch_serialized_dag_tasks")(dag.dag_id)
                else:
                    tasks = await self._adapter.fetch_dag_tasks(dag.dag_id)
                tasks_by_dag[dag.dag_id] = tasks

        await asyncio.gather(*(_pull_tasks(d) for d in dags))

        all_tasks: list[TaskMetadataDTO] = [
            task for dag in dags for task in tasks_by_dag.get(dag.dag_id, [])
        ]
        dependencies = await self._adapter.fetch_dag_dependencies(tasks_by_dag=tasks_by_dag)

        return TopologySnapshotDTO(
            dags=dags,
            tasks=all_tasks,
            dependencies=dependencies,
            synced_at=utc_now(),
        )


class OperationalFetcher:
    """
    Pulls dynamic DAG runs, task instances, and bounded on-demand task logs
    for Backend StateService polling tiers and AI Layer (C3).
    """

    def __init__(
        self,
        adapter: AbstractOrchestratorAdapter,
        *,
        max_concurrency: int = 5,
    ) -> None:
        self._adapter = adapter
        self._semaphore = asyncio.Semaphore(max(1, max_concurrency))

    async def fetch_operational_batch(
        self,
        dag_ids: Sequence[str],
        *,
        runs_per_dag: int = 5,
        states: list[str] | None = None,
    ) -> tuple[list[DagRunDTO], list[TaskInstanceDTO]]:
        all_runs: list[DagRunDTO] = []
        all_tis: list[TaskInstanceDTO] = []
        lock = asyncio.Lock()

        async def _fetch_for_dag(dag_id: str) -> None:
            async with self._semaphore:
                try:
                    runs = await self._adapter.fetch_dag_runs(
                        dag_id, limit=runs_per_dag, states=states
                    )
                except IntegrationError:
                    return

                dag_tis: list[TaskInstanceDTO] = []
                for r in runs:
                    try:
                        tis = await self._adapter.fetch_task_instances(dag_id, r.run_id)
                        dag_tis.extend(tis)
                    except IntegrationError:
                        continue

                async with lock:
                    all_runs.extend(runs)
                    all_tis.extend(dag_tis)

        await asyncio.gather(*(_fetch_for_dag(d_id) for d_id in dag_ids))
        return all_runs, all_tis

    async def get_task_log(
        self,
        dag_id: str,
        run_id: str,
        task_id: str,
        try_number: int = 1,
    ) -> TaskLogPayload:
        return await self._adapter.get_task_log(
            dag_id=dag_id,
            run_id=run_id,
            task_id=task_id,
            try_number=try_number,
        )


class DataNormalizer:
    """
    Idempotent ETL persistence layer normalizing validated DTOs into the 5 core
    PostgreSQL tables (`dags`, `tasks`, `dag_runs`, `task_instances`, `dag_dependencies`).
    """

    async def upsert_topology(
        self, session: AsyncSession, snapshot: TopologySnapshotDTO
    ) -> None:
        now = snapshot.synced_at

        # 1. Upsert DAGs
        for d in snapshot.dags:
            existing_dag = await session.get(DagModel, d.dag_id)
            if existing_dag is None:
                session.add(
                    DagModel(
                        dag_id=d.dag_id,
                        description=d.description,
                        is_paused=d.is_paused,
                        schedule=d.schedule,
                        tags=list(d.tags),
                        owner=d.owner,
                        group=d.group,
                        last_run=d.last_run,
                        next_run=d.next_run,
                        updated_at=now,
                    )
                )
            else:
                existing_dag.description = d.description
                existing_dag.is_paused = d.is_paused
                existing_dag.schedule = d.schedule
                existing_dag.tags = list(d.tags)
                existing_dag.owner = d.owner
                existing_dag.group = d.group
                if d.last_run is not None:
                    existing_dag.last_run = d.last_run
                existing_dag.next_run = d.next_run
                existing_dag.updated_at = now

        await session.flush()

        # 2. Upsert Tasks & prune stale tasks removed from synced DAGs
        tasks_by_dag: dict[str, dict[str, TaskMetadataDTO]] = {}
        for d in snapshot.dags:
            tasks_by_dag[d.dag_id] = {}
        for t in snapshot.tasks:
            tasks_by_dag.setdefault(t.dag_id, {})[t.task_id] = t

        for dag_id, task_dict in tasks_by_dag.items():
            existing_rows = (
                await session.execute(select(TaskModel).where(TaskModel.dag_id == dag_id))
            ).scalars().all()
            existing_map = {row.task_id: row for row in existing_rows}

            for stale_task_id, stale_row in existing_map.items():
                if stale_task_id not in task_dict:
                    await session.delete(stale_row)

            for task_id, dto in task_dict.items():
                row = existing_map.get(task_id)
                if row is None:
                    session.add(
                        TaskModel(
                            dag_id=dag_id,
                            task_id=task_id,
                            operator_type=dto.operator_type,
                            upstream_tasks=list(dto.upstream_tasks),
                            downstream_tasks=list(dto.downstream_tasks),
                            task_metadata=dict(dto.metadata),
                        )
                    )
                else:
                    row.operator_type = dto.operator_type
                    row.upstream_tasks = list(dto.upstream_tasks)
                    row.downstream_tasks = list(dto.downstream_tasks)
                    row.task_metadata = dict(dto.metadata)

        # 3. Replace / Sync Cross-DAG Dependencies cleanly without duplicates
        await session.execute(delete(DagDependencyModel))
        seen_edges: set[tuple[str, str, str, str]] = set()
        for dep in snapshot.dependencies:
            edge_key = (dep.source_dag_id, dep.target_dag_id, dep.type.value, dep.via)
            if edge_key in seen_edges:
                continue
            seen_edges.add(edge_key)
            session.add(
                DagDependencyModel(
                    source_dag_id=dep.source_dag_id,
                    target_dag_id=dep.target_dag_id,
                    type=dep.type.value,
                    via=dep.via,
                )
            )

        await session.commit()

    async def upsert_operational_state(
        self,
        session: AsyncSession,
        runs: Sequence[DagRunDTO],
        task_instances: Sequence[TaskInstanceDTO],
    ) -> None:
        # Ensure parent DAG placeholders exist if operational sync runs before metadata sync
        run_dag_ids = {r.dag_id for r in runs} | {ti.dag_id for ti in task_instances}
        if run_dag_ids:
            existing_dag_ids = set(
                (
                    await session.execute(
                        select(DagModel.dag_id).where(DagModel.dag_id.in_(run_dag_ids))
                    )
                ).scalars().all()
            )
            for missing_dag_id in run_dag_ids - existing_dag_ids:
                session.add(
                    DagModel(
                        dag_id=missing_dag_id,
                        is_paused=False,
                        tags=[],
                        group="default",
                        updated_at=utc_now(),
                    )
                )
            await session.flush()

        # Upsert DAG Runs & update DagModel.last_run when newer
        latest_logical_by_dag: dict[str, DagRunDTO] = {}
        for r in runs:
            existing_run = await session.get(DagRunModel, (r.dag_id, r.run_id))
            if existing_run is None:
                session.add(
                    DagRunModel(
                        dag_id=r.dag_id,
                        run_id=r.run_id,
                        state=r.state,
                        logical_date=r.logical_date,
                        start_date=r.start_date,
                        end_date=r.end_date,
                        conf=dict(r.conf),
                        triggered_by=r.triggered_by,
                    )
                )
            else:
                existing_run.state = r.state
                existing_run.logical_date = r.logical_date
                existing_run.start_date = r.start_date
                existing_run.end_date = r.end_date
                existing_run.conf = dict(r.conf)
                existing_run.triggered_by = r.triggered_by

            if r.logical_date is not None:
                prev = latest_logical_by_dag.get(r.dag_id)
                if prev is None or (prev.logical_date and r.logical_date > prev.logical_date):
                    latest_logical_by_dag[r.dag_id] = r

        for dag_id, latest_r in latest_logical_by_dag.items():
            dag_row = await session.get(DagModel, dag_id)
            if dag_row is not None and latest_r.logical_date is not None:
                existing_last_run = ensure_utc(dag_row.last_run)
                if existing_last_run is None or latest_r.logical_date > existing_last_run:
                    dag_row.last_run = latest_r.logical_date

        await session.flush()

        # Upsert Task Instances
        for ti in task_instances:
            existing_ti = await session.get(
                TaskInstanceModel, (ti.dag_id, ti.run_id, ti.task_id)
            )
            if existing_ti is None:
                session.add(
                    TaskInstanceModel(
                        dag_id=ti.dag_id,
                        run_id=ti.run_id,
                        task_id=ti.task_id,
                        state=ti.state,
                        start_date=ti.start_date,
                        end_date=ti.end_date,
                        duration=ti.duration,
                        try_number=ti.try_number,
                        log_reference=ti.log_reference,
                    )
                )
            else:
                existing_ti.state = ti.state
                existing_ti.start_date = ti.start_date
                existing_ti.end_date = ti.end_date
                existing_ti.duration = ti.duration
                existing_ti.try_number = ti.try_number
                existing_ti.log_reference = ti.log_reference

        await session.commit()
