from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
import time

from app.db.base import utc_now
from app.schemas.integration import (
    DagRunDTO,
    DeltaEventType,
    StateDeltaEventDTO,
    TaskInstanceDTO,
)

ACTIVE_RUN_STATES: frozenset[str] = frozenset({"running", "queued", "scheduled", "restarting"})


@dataclass
class AdaptivePollingRegistry:
    """
    Tiered polling scheduler helper for Backend Core's Execution Monitor:
      - Active DAGs (running / queued): fast tier (default 3.0s, spec 2–5s)
      - Idle DAGs (no active runs): slow tier (default 45.0s, spec 30–60s)
    """

    active_interval_sec: float = 3.0
    idle_interval_sec: float = 45.0
    _active_dags: set[str] = field(default_factory=set)
    _last_polled_at: dict[str, float] = field(default_factory=dict)

    def mark_dag_activity(self, dag_id: str, recent_run_states: Sequence[str]) -> None:
        is_active = any(s.lower() in ACTIVE_RUN_STATES for s in recent_run_states)
        if is_active:
            self._active_dags.add(dag_id)
        else:
            self._active_dags.discard(dag_id)

    def due_dags(self, all_dag_ids: Sequence[str], *, now: float | None = None) -> list[str]:
        current = time.monotonic() if now is None else now
        due: list[str] = []
        for dag_id in all_dag_ids:
            last_ts = self._last_polled_at.get(dag_id)
            threshold = (
                self.active_interval_sec
                if dag_id in self._active_dags
                else self.idle_interval_sec
            )
            if last_ts is None or (current - last_ts) >= threshold:
                due.append(dag_id)
        return due

    def record_polled(self, dag_ids: Sequence[str], *, now: float | None = None) -> None:
        current = time.monotonic() if now is None else now
        for dag_id in dag_ids:
            self._last_polled_at[dag_id] = current


@dataclass
class StateDeltaTracker:
    """
    In-memory state diffing engine tracking transitions across polling cycles.
    Produces `StateDeltaEventDTO` objects whenever a DAG Run or Task Instance
    enters a new state (or increments `try_number` on Retry), enabling Backend Core
    to push minimal delta events over WebSocket (`p95 <= 5s`).
    """

    _run_states: dict[tuple[str, str], str] = field(default_factory=dict)
    _task_states: dict[tuple[str, str, str], tuple[str, int]] = field(default_factory=dict)

    def compute_deltas(
        self,
        runs: Sequence[DagRunDTO],
        task_instances: Sequence[TaskInstanceDTO],
    ) -> list[StateDeltaEventDTO]:
        now = utc_now()
        events: list[StateDeltaEventDTO] = []

        for r in runs:
            r_key = (r.dag_id, r.run_id)
            prev_state = self._run_states.get(r_key)
            if prev_state != r.state:
                self._run_states[r_key] = r.state
                events.append(
                    StateDeltaEventDTO(
                        event_type=DeltaEventType.DAG_RUN_STATE_CHANGED,
                        dag_id=r.dag_id,
                        run_id=r.run_id,
                        old_state=prev_state,
                        new_state=r.state,
                        try_number=1,
                        emitted_at=now,
                    )
                )

        for ti in task_instances:
            ti_key = (ti.dag_id, ti.run_id, ti.task_id)
            prev_entry = self._task_states.get(ti_key)
            prev_state = prev_entry[0] if prev_entry else None
            prev_try = prev_entry[1] if prev_entry else None

            if prev_state != ti.state or prev_try != ti.try_number:
                self._task_states[ti_key] = (ti.state, ti.try_number)
                events.append(
                    StateDeltaEventDTO(
                        event_type=DeltaEventType.TASK_INSTANCE_STATE_CHANGED,
                        dag_id=ti.dag_id,
                        run_id=ti.run_id,
                        task_id=ti.task_id,
                        old_state=prev_state,
                        new_state=ti.state,
                        try_number=ti.try_number,
                        emitted_at=now,
                    )
                )

        return events
