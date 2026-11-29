from __future__ import annotations

from abc import ABC, abstractmethod
import asyncio
from datetime import datetime
import time
from typing import Any

from app.schemas.integration import (
    AirflowHealthStatus,
    CommandExecutionResult,
    DagDependencyDTO,
    DagMetadataDTO,
    DagRunDTO,
    TaskInstanceDTO,
    TaskLogPayload,
    TaskMetadataDTO,
)


class IntegrationError(Exception):
    """Base exception for orchestrator integration errors."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class AirflowAuthError(IntegrationError):
    """Raised when Airflow credentials or JWT token acquisition fails."""


class AirflowUnavailableError(IntegrationError):
    """Raised when Airflow cannot be reached or times out after retries."""


class AirflowRateLimitError(IntegrationError):
    """Raised when Airflow returns HTTP 429 and retries are exhausted."""


class AirflowNotFoundError(IntegrationError):
    """Raised when a requested DAG, DAG Run, or Task Instance does not exist."""


class AsyncRateLimiter:
    """
    Lightweight async token-bucket rate limiter protecting Airflow API Server
    from burst overload during multi-DAG polling.
    """

    def __init__(self, rate_per_sec: float = 10.0, burst: int | None = None) -> None:
        if rate_per_sec <= 0:
            raise ValueError("rate_per_sec must be positive")
        self.rate_per_sec = rate_per_sec
        self.capacity = float(burst if burst is not None else max(1, int(rate_per_sec)))
        self._tokens = self.capacity
        self._updated_at = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        while True:
            async with self._lock:
                now = time.monotonic()
                elapsed = now - self._updated_at
                self._updated_at = now
                self._tokens = min(self.capacity, self._tokens + elapsed * self.rate_per_sec)

                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return

                wait_time = (1.0 - self._tokens) / self.rate_per_sec
            await asyncio.sleep(wait_time)


class AbstractOrchestratorAdapter(ABC):
    """Non-intrusive Pull & Command contract between Pipeverse and the Orchestrator."""

    @abstractmethod
    async def check_health(self) -> AirflowHealthStatus:
        raise NotImplementedError

    @abstractmethod
    async def fetch_dags(self, only_active: bool = True) -> list[DagMetadataDTO]:
        raise NotImplementedError

    @abstractmethod
    async def fetch_dag_tasks(self, dag_id: str) -> list[TaskMetadataDTO]:
        raise NotImplementedError

    @abstractmethod
    async def fetch_dag_dependencies(
        self, tasks_by_dag: dict[str, list[TaskMetadataDTO]] | None = None
    ) -> list[DagDependencyDTO]:
        raise NotImplementedError

    @abstractmethod
    async def fetch_dag_runs(
        self, dag_id: str, limit: int = 25, states: list[str] | None = None
    ) -> list[DagRunDTO]:
        raise NotImplementedError

    @abstractmethod
    async def fetch_task_instances(
        self, dag_id: str, run_id: str
    ) -> list[TaskInstanceDTO]:
        raise NotImplementedError

    @abstractmethod
    async def get_task_log(
        self,
        dag_id: str,
        run_id: str,
        task_id: str,
        try_number: int = 1,
    ) -> TaskLogPayload:
        raise NotImplementedError

    @abstractmethod
    async def trigger_dag(
        self,
        dag_id: str,
        conf: dict[str, Any] | None = None,
        logical_date: datetime | None = None,
        dag_run_id: str | None = None,
    ) -> CommandExecutionResult:
        raise NotImplementedError

    @abstractmethod
    async def pause_dag(self, dag_id: str, is_paused: bool) -> CommandExecutionResult:
        raise NotImplementedError

    @abstractmethod
    async def clear_task_instance(
        self,
        dag_id: str,
        run_id: str,
        task_id: str,
        include_downstream: bool = True,
        only_failed: bool = False,
    ) -> CommandExecutionResult:
        raise NotImplementedError
