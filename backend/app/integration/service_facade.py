from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.db.session import AsyncSessionLocal
from app.integration.airflow_adapter import AirflowAdapter
from app.integration.base import AbstractOrchestratorAdapter
from app.integration.collector import DataNormalizer, MetadataCollector, OperationalFetcher
from app.integration.history_repository import ExecutionHistoryRepository
from app.integration.monitor import AdaptivePollingRegistry, StateDeltaTracker
from app.models.pipeline import DagModel
from app.schemas.integration import (
    AirflowHealthStatus,
    CommandExecutionResult,
    StateDeltaEventDTO,
    TaskLogPayload,
    TopologySnapshotDTO,
)


class IntegrationFacade:
    """
    Turnkey integration bridge connecting Module 01 (Data Engineering) with:
      - Backend Core (`StateService` WebSocket deltas, `CommandService`, REST endpoints)
      - AI Layer (`C3` Operational Data Adapter: topology, recent runs, bounded logs)
      - 3D Workspace (grouped DAG layers & cross-DAG dependencies)
    """

    def __init__(
        self,
        *,
        adapter: AbstractOrchestratorAdapter | None = None,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        settings: Settings | None = None,
        active_poll_sec: float = 3.0,
        idle_poll_sec: float = 45.0,
    ) -> None:
        self._settings = settings or get_settings()
        self.adapter: AbstractOrchestratorAdapter = adapter or AirflowAdapter(self._settings)
        self.session_factory = session_factory or AsyncSessionLocal
        self.collector = MetadataCollector(self.adapter)
        self.fetcher = OperationalFetcher(self.adapter)
        self.normalizer = DataNormalizer()
        self.history = ExecutionHistoryRepository()
        self.polling_registry = AdaptivePollingRegistry(
            active_interval_sec=active_poll_sec,
            idle_interval_sec=idle_poll_sec,
        )
        self.delta_tracker = StateDeltaTracker()

    async def aclose(self) -> None:
        if hasattr(self.adapter, "aclose"):
            await getattr(self.adapter, "aclose")()

    async def check_orchestrator_health(self) -> AirflowHealthStatus:
        return await self.adapter.check_health()

    async def sync_topology_once(self, *, only_active: bool = True) -> TopologySnapshotDTO:
        """Pull DAGs, serialized Tasks, and Cross-DAG Dependencies and normalize into DB."""
        snapshot = await self.collector.collect_topology_snapshot(only_active=only_active)
        async with self.session_factory() as session:
            await self.normalizer.upsert_topology(session, snapshot)
        return snapshot

    async def sync_operational_once(
        self,
        *,
        force_all: bool = False,
        runs_per_dag: int = 5,
        now_monotonic: float | None = None,
    ) -> list[StateDeltaEventDTO]:
        """
        Execute one adaptive polling cycle:
          1. Determine due DAGs (3s active tier vs 45s idle tier, or all if `force_all=True`)
          2. Pull `dag_runs` & `task_instances` from Airflow
          3. Upsert into Platform PostgreSQL
          4. Update active/idle tier classification
          5. Return `StateDeltaEventDTO` list for WebSocket broadcast
        """
        async with self.session_factory() as session:
            known_dag_ids = list(
                (await session.execute(select(DagModel.dag_id))).scalars().all()
            )

        if not known_dag_ids:
            snapshot = await self.sync_topology_once()
            known_dag_ids = [d.dag_id for d in snapshot.dags]

        target_dags = (
            known_dag_ids
            if force_all
            else self.polling_registry.due_dags(known_dag_ids, now=now_monotonic)
        )
        if not target_dags:
            return []

        runs, tis = await self.fetcher.fetch_operational_batch(
            target_dags, runs_per_dag=runs_per_dag
        )
        self.polling_registry.record_polled(target_dags, now=now_monotonic)

        states_by_dag: dict[str, list[str]] = defaultdict(list)
        for r in runs:
            states_by_dag[r.dag_id].append(r.state)
        for d_id in target_dags:
            self.polling_registry.mark_dag_activity(d_id, states_by_dag.get(d_id, []))

        async with self.session_factory() as session:
            await self.normalizer.upsert_operational_state(session, runs, tis)

        return self.delta_tracker.compute_deltas(runs, tis)

    async def get_task_log(
        self,
        dag_id: str,
        run_id: str,
        task_id: str,
        try_number: int = 1,
    ) -> TaskLogPayload:
        return await self.fetcher.get_task_log(
            dag_id=dag_id,
            run_id=run_id,
            task_id=task_id,
            try_number=try_number,
        )

    async def trigger_pipeline(
        self,
        dag_id: str,
        *,
        conf: dict[str, Any] | None = None,
        logical_date: datetime | None = None,
    ) -> CommandExecutionResult:
        res = await self.adapter.trigger_dag(
            dag_id=dag_id, conf=conf, logical_date=logical_date
        )
        if res.accepted:
            self.polling_registry.mark_dag_activity(dag_id, ["queued"])
        return res

    async def set_pipeline_paused(
        self, dag_id: str, *, is_paused: bool
    ) -> CommandExecutionResult:
        res = await self.adapter.pause_dag(dag_id=dag_id, is_paused=is_paused)
        if res.accepted:
            async with self.session_factory() as session:
                dag_row = await session.get(DagModel, dag_id)
                if dag_row is not None:
                    dag_row.is_paused = is_paused
                    await session.commit()
        return res

    async def retry_task_instance(
        self,
        dag_id: str,
        run_id: str,
        task_id: str,
        *,
        include_downstream: bool = True,
    ) -> CommandExecutionResult:
        res = await self.adapter.clear_task_instance(
            dag_id=dag_id,
            run_id=run_id,
            task_id=task_id,
            include_downstream=include_downstream,
        )
        if res.accepted:
            self.polling_registry.mark_dag_activity(dag_id, ["running"])
        return res


_DEFAULT_FACADE: IntegrationFacade | None = None


def get_integration_facade() -> IntegrationFacade:
    """Singleton provider suitable for FastAPI `Depends(get_integration_facade)`."""
    global _DEFAULT_FACADE
    if _DEFAULT_FACADE is None:
        _DEFAULT_FACADE = IntegrationFacade()
    return _DEFAULT_FACADE
