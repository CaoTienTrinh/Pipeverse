"""
Airflow 3.x / 2.x & Local Offline Testing Compatibility Layer.
Inside Airflow 3 containers, imports native `airflow.sdk` and `airflow.providers.standard.*`.
When imported outside Linux/Docker (e.g., Windows local pytest suite), provides lightweight
pure-Python DAG/Operator representations with identical graph topology attributes.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from contextvars import ContextVar
from datetime import datetime, timedelta
from typing import Any

AIRFLOW_NATIVE_AVAILABLE = False

try:
    # Airflow 3.x preferred SDK & Standard Provider imports
    from airflow.sdk import Asset, DAG  # type: ignore[import-not-found]
    from airflow.providers.standard.operators.python import PythonOperator  # type: ignore[import-not-found]
    from airflow.providers.standard.operators.trigger_dagrun import TriggerDagRunOperator  # type: ignore[import-not-found]
    from airflow.providers.standard.sensors.external_task import ExternalTaskSensor  # type: ignore[import-not-found]

    AIRFLOW_NATIVE_AVAILABLE = True
except ImportError:
    try:
        # Airflow 2.10+ fallback imports
        from airflow import DAG  # type: ignore[import-not-found, no-redef]
        from airflow.datasets import Dataset as Asset  # type: ignore[import-not-found, no-redef]
        from airflow.operators.python import PythonOperator  # type: ignore[import-not-found, no-redef]
        from airflow.operators.trigger_dagrun import TriggerDagRunOperator  # type: ignore[import-not-found, no-redef]
        from airflow.sensors.external_task import ExternalTaskSensor  # type: ignore[import-not-found, no-redef]

        AIRFLOW_NATIVE_AVAILABLE = True
    except ImportError:
        # Pure-Python offline graph representation for local Windows unit tests
        _ACTIVE_DAG: ContextVar["DAG | None"] = ContextVar("_ACTIVE_DAG", default=None)

        class Asset:  # type: ignore[no-redef]
            def __init__(self, uri: str) -> None:
                self.uri = uri

            def __repr__(self) -> str:
                return f"Asset({self.uri!r})"

            def __eq__(self, other: object) -> bool:
                return isinstance(other, Asset) and self.uri == other.uri

            def __hash__(self) -> int:
                return hash(self.uri)

        class BaseShimOperator:
            _task_type: str = "BaseOperator"

            def __init__(
                self,
                *,
                task_id: str,
                dag: "DAG | None" = None,
                inlets: Sequence[Asset] | None = None,
                outlets: Sequence[Asset] | None = None,
                execution_timeout: timedelta | None = None,
                **kwargs: Any,
            ) -> None:
                self.task_id = task_id
                self.inlets = list(inlets or [])
                self.outlets = list(outlets or [])
                self.execution_timeout = execution_timeout
                self.extra_kwargs = kwargs
                self.upstream_task_ids: set[str] = set()
                self.downstream_task_ids: set[str] = set()

                target_dag = dag or _ACTIVE_DAG.get()
                self.dag = target_dag
                if target_dag is not None:
                    target_dag.add_task(self)

            def set_downstream(self, other: "BaseShimOperator | Sequence[BaseShimOperator]") -> Any:
                targets = [other] if isinstance(other, BaseShimOperator) else list(other)
                for t in targets:
                    self.downstream_task_ids.add(t.task_id)
                    t.upstream_task_ids.add(self.task_id)
                return other

            def __rshift__(self, other: "BaseShimOperator | Sequence[BaseShimOperator]") -> Any:
                return self.set_downstream(other)

            def __rrshift__(self, other: Sequence["BaseShimOperator"]) -> "BaseShimOperator":
                for src in other:
                    src.set_downstream(self)
                return self

        class PythonOperator(BaseShimOperator):  # type: ignore[no-redef]
            _task_type = "PythonOperator"

            def __init__(
                self,
                *,
                task_id: str,
                python_callable: Callable[..., Any],
                op_kwargs: dict[str, Any] | None = None,
                **kwargs: Any,
            ) -> None:
                super().__init__(task_id=task_id, **kwargs)
                self.python_callable = python_callable
                self.op_kwargs = op_kwargs or {}

        class TriggerDagRunOperator(BaseShimOperator):  # type: ignore[no-redef]
            _task_type = "TriggerDagRunOperator"

            def __init__(
                self,
                *,
                task_id: str,
                trigger_dag_id: str,
                wait_for_completion: bool = False,
                reset_dag_run: bool = True,
                **kwargs: Any,
            ) -> None:
                super().__init__(task_id=task_id, **kwargs)
                self.trigger_dag_id = trigger_dag_id
                self.wait_for_completion = wait_for_completion
                self.reset_dag_run = reset_dag_run

        class ExternalTaskSensor(BaseShimOperator):  # type: ignore[no-redef]
            _task_type = "ExternalTaskSensor"

            def __init__(
                self,
                *,
                task_id: str,
                external_dag_id: str,
                external_task_id: str | None = None,
                allowed_states: Sequence[str] | None = None,
                poke_interval: float = 30.0,
                timeout: float = 600.0,
                mode: str = "reschedule",
                **kwargs: Any,
            ) -> None:
                super().__init__(task_id=task_id, **kwargs)
                self.external_dag_id = external_dag_id
                self.external_task_id = external_task_id
                self.allowed_states = list(allowed_states or ["success"])
                self.poke_interval = poke_interval
                self.timeout = timeout
                self.mode = mode

        class DAG:  # type: ignore[no-redef]
            def __init__(
                self,
                dag_id: str,
                *,
                description: str | None = None,
                schedule: Any = None,
                start_date: datetime | None = None,
                catchup: bool = False,
                tags: Sequence[str] | None = None,
                default_args: dict[str, Any] | None = None,
                max_active_runs: int = 1,
                **kwargs: Any,
            ) -> None:
                self.dag_id = dag_id
                self.description = description
                self.schedule = schedule
                self.start_date = start_date
                self.catchup = catchup
                self.tags = list(tags or [])
                self.default_args = dict(default_args or {})
                self.max_active_runs = max_active_runs
                self.extra_kwargs = kwargs
                self.task_dict: dict[str, BaseShimOperator] = {}
                self._token: Any = None

            @property
            def tasks(self) -> list[BaseShimOperator]:
                return list(self.task_dict.values())

            def add_task(self, task: BaseShimOperator) -> None:
                if task.task_id in self.task_dict:
                    raise ValueError(f"Duplicate task_id '{task.task_id}' in DAG '{self.dag_id}'")
                self.task_dict[task.task_id] = task

            def __enter__(self) -> "DAG":
                self._token = _ACTIVE_DAG.set(self)
                return self

            def __exit__(self, *_exc: object) -> None:
                if self._token is not None:
                    _ACTIVE_DAG.reset(self._token)

__all__ = [
    "AIRFLOW_NATIVE_AVAILABLE",
    "Asset",
    "DAG",
    "ExternalTaskSensor",
    "PythonOperator",
    "TriggerDagRunOperator",
]
