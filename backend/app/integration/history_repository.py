from __future__ import annotations

from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import ensure_utc, utc_now
from app.integration.collector import OperationalFetcher
from app.models.pipeline import (
    DagDependencyModel,
    DagModel,
    DagRunModel,
    TaskInstanceModel,
    TaskModel,
)
from app.schemas.integration import (
    DagDependencyDTO,
    DagExecutionStatsDTO,
    DagMetadataDTO,
    DagRunDTO,
    DependencyType,
    ExecutionHistoryFilter,
    SystemOverviewMetricsDTO,
    TaskInstanceDTO,
    TaskMetadataDTO,
    serialize_utc_iso,
)


def _dag_row_to_dto(row: DagModel) -> DagMetadataDTO:
    owner_list = [row.owner] if row.owner else []
    return DagMetadataDTO(
        dag_id=row.dag_id,
        description=row.description,
        is_paused=row.is_paused,
        schedule=row.schedule,
        tags=list(row.tags or []),
        owners=owner_list,
        owner=row.owner,
        group=row.group,
        last_run=ensure_utc(row.last_run),
        next_run=ensure_utc(row.next_run),
    )


def _task_row_to_dto(row: TaskModel) -> TaskMetadataDTO:
    meta = dict(row.task_metadata or {})
    tg = meta.get("task_group")
    return TaskMetadataDTO(
        dag_id=row.dag_id,
        task_id=row.task_id,
        operator_type=row.operator_type,
        upstream_tasks=list(row.upstream_tasks or []),
        downstream_tasks=list(row.downstream_tasks or []),
        task_group=str(tg) if tg else None,
        metadata=meta,
    )


def _run_row_to_dto(row: DagRunModel) -> DagRunDTO:
    return DagRunDTO(
        dag_id=row.dag_id,
        run_id=row.run_id,
        state=row.state,
        logical_date=ensure_utc(row.logical_date),
        start_date=ensure_utc(row.start_date),
        end_date=ensure_utc(row.end_date),
        conf=dict(row.conf or {}),
        triggered_by=row.triggered_by,
    )


def _ti_row_to_dto(row: TaskInstanceModel) -> TaskInstanceDTO:
    return TaskInstanceDTO(
        dag_id=row.dag_id,
        run_id=row.run_id,
        task_id=row.task_id,
        state=row.state,
        start_date=ensure_utc(row.start_date),
        end_date=ensure_utc(row.end_date),
        duration=row.duration,
        try_number=row.try_number,
        log_reference=row.log_reference,
    )


class ExecutionHistoryRepository:
    """
    Async read-optimized repository over Platform PostgreSQL providing:
      - Paginated DAG Run & Task Instance execution history (`UC-03`, `UC-05`)
      - Per-DAG reliability & duration statistics
      - Dashboard & AI System Summary metrics (`UC-01`)
      - Exact topology & execution context dictionaries for AI Layer (C3) & 3D Workspace
    """

    async def list_dags(
        self,
        session: AsyncSession,
        *,
        group: str | None = None,
        include_paused: bool = True,
        search: str | None = None,
    ) -> list[DagMetadataDTO]:
        stmt = select(DagModel).order_by(DagModel.group, DagModel.dag_id)
        if group:
            stmt = stmt.where(DagModel.group == group.lower().strip())
        if not include_paused:
            stmt = stmt.where(DagModel.is_paused.is_(False))
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(DagModel.dag_id.ilike(pattern))

        rows = (await session.execute(stmt)).scalars().all()
        return [_dag_row_to_dto(r) for r in rows]

    async def get_3d_workspace_topology(
        self, session: AsyncSession, *, dag_id: str | None = None
    ) -> dict[str, Any]:
        """
        Fetch multi-layer 3D graph structure (DAGs, intra-DAG Tasks, Cross-DAG Dependencies).
        """
        dag_stmt = select(DagModel).order_by(DagModel.group, DagModel.dag_id)
        task_stmt = select(TaskModel).order_by(TaskModel.dag_id, TaskModel.task_id)
        dep_stmt = select(DagDependencyModel).order_by(
            DagDependencyModel.source_dag_id, DagDependencyModel.target_dag_id
        )

        if dag_id:
            dag_stmt = dag_stmt.where(DagModel.dag_id == dag_id)
            task_stmt = task_stmt.where(TaskModel.dag_id == dag_id)
            dep_stmt = dep_stmt.where(
                (DagDependencyModel.source_dag_id == dag_id)
                | (DagDependencyModel.target_dag_id == dag_id)
            )

        dags = [_dag_row_to_dto(r) for r in (await session.execute(dag_stmt)).scalars().all()]
        tasks = [_task_row_to_dto(r) for r in (await session.execute(task_stmt)).scalars().all()]
        deps = [
            DagDependencyDTO(
                source_dag_id=d.source_dag_id,
                target_dag_id=d.target_dag_id,
                type=DependencyType(d.type),
                via=d.via,
            )
            for d in (await session.execute(dep_stmt)).scalars().all()
        ]
        return {
            "dags": [d.model_dump(mode="json") for d in dags],
            "tasks": [t.model_dump(mode="json") for t in tasks],
            "dependencies": [dep.model_dump(mode="json") for dep in deps],
        }

    async def list_execution_history(
        self, session: AsyncSession, query: ExecutionHistoryFilter
    ) -> tuple[list[DagRunDTO], int]:
        """Return `(runs_page, total_matching_count)` ordered newest `logical_date` first."""
        conditions = []
        if query.dag_id:
            conditions.append(DagRunModel.dag_id == query.dag_id)
        if query.states:
            norm_states = [s.lower().strip() for s in query.states if s]
            if norm_states:
                conditions.append(DagRunModel.state.in_(norm_states))
        if query.triggered_by:
            conditions.append(DagRunModel.triggered_by == query.triggered_by)
        if query.since:
            conditions.append(DagRunModel.logical_date >= query.since)
        if query.until:
            conditions.append(DagRunModel.logical_date <= query.until)

        count_stmt = select(func.count()).select_from(DagRunModel)
        data_stmt = select(DagRunModel)
        for cond in conditions:
            count_stmt = count_stmt.where(cond)
            data_stmt = data_stmt.where(cond)

        total_count = int((await session.execute(count_stmt)).scalar_one() or 0)
        data_stmt = (
            data_stmt.order_by(desc(DagRunModel.logical_date), desc(DagRunModel.run_id))
            .limit(query.limit)
            .offset(query.offset)
        )
        rows = (await session.execute(data_stmt)).scalars().all()
        return [_run_row_to_dto(r) for r in rows], total_count

    async def get_dag_run_with_tasks(
        self, session: AsyncSession, dag_id: str, run_id: str
    ) -> tuple[DagRunDTO, list[TaskInstanceDTO]] | None:
        run_row = await session.get(DagRunModel, (dag_id, run_id))
        if run_row is None:
            return None

        ti_rows = (
            await session.execute(
                select(TaskInstanceModel)
                .where(
                    TaskInstanceModel.dag_id == dag_id,
                    TaskInstanceModel.run_id == run_id,
                )
                .order_by(TaskInstanceModel.task_id)
            )
        ).scalars().all()
        return _run_row_to_dto(run_row), [_ti_row_to_dto(ti) for ti in ti_rows]

    async def get_dag_execution_stats(
        self, session: AsyncSession, dag_id: str
    ) -> DagExecutionStatsDTO:
        runs = (
            await session.execute(
                select(DagRunModel)
                .where(DagRunModel.dag_id == dag_id)
                .order_by(desc(DagRunModel.logical_date))
            )
        ).scalars().all()

        total = len(runs)
        success = sum(1 for r in runs if r.state == "success")
        failed = sum(1 for r in runs if r.state == "failed")
        running = sum(1 for r in runs if r.state in {"running", "queued"})
        rate = round((success / total) * 100.0, 2) if total > 0 else 0.0

        dur_row = (
            await session.execute(
                select(
                    func.avg(TaskInstanceModel.duration),
                    func.max(TaskInstanceModel.duration),
                ).where(
                    TaskInstanceModel.dag_id == dag_id,
                    TaskInstanceModel.duration.is_not(None),
                )
            )
        ).one()
        avg_dur = round(float(dur_row[0]), 3) if dur_row[0] is not None else None
        max_dur = round(float(dur_row[1]), 3) if dur_row[1] is not None else None

        latest = runs[0] if runs else None
        return DagExecutionStatsDTO(
            dag_id=dag_id,
            total_runs=total,
            success_runs=success,
            failed_runs=failed,
            running_runs=running,
            success_rate=rate,
            avg_task_duration_sec=avg_dur,
            max_task_duration_sec=max_dur,
            latest_run_id=latest.run_id if latest else None,
            latest_state=latest.state if latest else None,
            latest_logical_date=ensure_utc(latest.logical_date) if latest else None,
        )

    async def get_system_overview_metrics(
        self,
        session: AsyncSession,
        *,
        long_running_threshold_sec: float = 300.0,
        alert_limit: int = 10,
    ) -> SystemOverviewMetricsDTO:
        dags = (await session.execute(select(DagModel))).scalars().all()
        total_dags = len(dags)
        paused_dags = sum(1 for d in dags if d.is_paused)
        dags_by_group: dict[str, int] = {}
        for d in dags:
            dags_by_group[d.group] = dags_by_group.get(d.group, 0) + 1

        # Determine latest run state per DAG
        all_runs = (
            await session.execute(
                select(DagRunModel).order_by(
                    DagRunModel.dag_id, desc(DagRunModel.logical_date)
                )
            )
        ).scalars().all()
        latest_state_by_dag: dict[str, str] = {}
        for r in all_runs:
            if r.dag_id not in latest_state_by_dag:
                latest_state_by_dag[r.dag_id] = r.state

        running_dags = sum(
            1 for st in latest_state_by_dag.values() if st in {"running", "queued"}
        )
        failed_dags = sum(1 for st in latest_state_by_dag.values() if st == "failed")
        healthy_dags = sum(1 for st in latest_state_by_dag.values() if st == "success")

        failed_ti_rows = (
            await session.execute(
                select(TaskInstanceModel)
                .where(TaskInstanceModel.state.in_(["failed", "upstream_failed"]))
                .order_by(desc(TaskInstanceModel.end_date))
                .limit(alert_limit)
            )
        ).scalars().all()

        long_ti_rows = (
            await session.execute(
                select(TaskInstanceModel)
                .where(
                    TaskInstanceModel.duration.is_not(None),
                    TaskInstanceModel.duration >= long_running_threshold_sec,
                )
                .order_by(desc(TaskInstanceModel.duration))
                .limit(alert_limit)
            )
        ).scalars().all()

        return SystemOverviewMetricsDTO(
            total_dags=total_dags,
            paused_dags=paused_dags,
            running_dags=running_dags,
            failed_dags=failed_dags,
            healthy_dags=healthy_dags,
            dags_by_group=dags_by_group,
            recent_failed_tasks=[_ti_row_to_dto(r) for r in failed_ti_rows],
            long_running_tasks=[_ti_row_to_dto(r) for r in long_ti_rows],
            generated_at=utc_now(),
        )

    # -------------------------------------------------------------------------
    # AI Layer (C3 Operational Data Adapter) Compatible Helpers
    # -------------------------------------------------------------------------
    async def get_dag_topology_for_ai(
        self, session: AsyncSession, dag_id: str
    ) -> dict[str, Any]:
        dag_row = await session.get(DagModel, dag_id)
        if dag_row is None:
            return {"error": f"DAG '{dag_id}' not found in Platform DB."}

        task_rows = (
            await session.execute(
                select(TaskModel)
                .where(TaskModel.dag_id == dag_id)
                .order_by(TaskModel.task_id)
            )
        ).scalars().all()

        tasks_dict = {
            t.task_id: {
                "task_id": t.task_id,
                "operator": t.operator_type,
                "upstream_task_ids": list(t.upstream_tasks or []),
                "downstream_task_ids": list(t.downstream_tasks or []),
            }
            for t in task_rows
        }
        return {
            "dag_id": dag_row.dag_id,
            "description": dag_row.description,
            "is_paused": dag_row.is_paused,
            "schedule": dag_row.schedule,
            "group": dag_row.group,
            "tasks": tasks_dict,
        }

    async def get_recent_runs_for_ai(
        self, session: AsyncSession, dag_id: str, limit: int = 5
    ) -> list[dict[str, Any]]:
        runs = (
            await session.execute(
                select(DagRunModel)
                .where(DagRunModel.dag_id == dag_id)
                .order_by(desc(DagRunModel.logical_date))
                .limit(limit)
            )
        ).scalars().all()

        results: list[dict[str, Any]] = []
        for r in runs:
            tis = (
                await session.execute(
                    select(TaskInstanceModel).where(
                        TaskInstanceModel.dag_id == dag_id,
                        TaskInstanceModel.run_id == r.run_id,
                    )
                )
            ).scalars().all()
            log_dt = ensure_utc(r.logical_date)
            results.append(
                {
                    "run_id": r.run_id,
                    "state": r.state,
                    "logical_date": serialize_utc_iso(log_dt) if log_dt else None,
                    "task_states": {ti.task_id: ti.state for ti in tis},
                }
            )
        return results

    async def get_task_instance_detail_for_ai(
        self,
        session: AsyncSession,
        dag_id: str,
        task_id: str,
        *,
        run_id: str | None = None,
        log_fetcher: OperationalFetcher | None = None,
    ) -> dict[str, Any]:
        if run_id is None:
            latest_run = (
                await session.execute(
                    select(DagRunModel)
                    .where(DagRunModel.dag_id == dag_id)
                    .order_by(desc(DagRunModel.logical_date))
                    .limit(1)
                )
            ).scalar_one_or_none()
            if latest_run is None:
                return {"error": f"No runs found for DAG '{dag_id}'."}
            target_run_id = latest_run.run_id
        else:
            target_run_id = run_id

        ti = await session.get(TaskInstanceModel, (dag_id, target_run_id, task_id))
        if ti is None:
            return {
                "error": f"Task '{task_id}' not found in run '{target_run_id}' of DAG '{dag_id}'."
            }

        payload: dict[str, Any] = {
            "dag_id": dag_id,
            "run_id": target_run_id,
            "task_id": task_id,
            "state": ti.state,
            "try_number": ti.try_number,
            "duration_sec": ti.duration,
        }
        if log_fetcher is not None:
            log_res = await log_fetcher.get_task_log(
                dag_id=dag_id,
                run_id=target_run_id,
                task_id=task_id,
                try_number=max(1, ti.try_number),
            )
            payload["log"] = log_res.content
            payload["source_status"] = log_res.source_status.value
            payload["retrieved_at"] = serialize_utc_iso(log_res.retrieved_at)
            payload["is_truncated"] = log_res.is_truncated
        return payload
