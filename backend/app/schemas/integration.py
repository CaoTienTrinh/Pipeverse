from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from enum import Enum
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
)

CANONICAL_DAG_GROUPS: tuple[str, ...] = ("sales", "finance", "reporting", "ops")


def utc_now() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(timezone.utc)


def parse_utc_datetime(value: Any) -> Any:
    """
    Parse ISO-8601 strings or datetime instances into timezone-aware UTC datetimes.
    Non-string / non-datetime types (e.g., int, bool, list) are passed through unchanged
    so Pydantic's `strict=True` rejects invalid types with ValidationError.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    if isinstance(value, str):
        cleaned = value.strip()
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        parsed = datetime.fromisoformat(cleaned)
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    return value


def serialize_utc_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


UTCDateTime = Annotated[
    datetime,
    BeforeValidator(parse_utc_datetime),
    PlainSerializer(serialize_utc_iso, return_type=str, when_used="json"),
]


def infer_dag_group(tags: Sequence[str], explicit_group: str | None = None) -> str:
    """Map DAG tags into one of the 4 canonical 3D layer groups (or 'default')."""
    if explicit_group and explicit_group.strip():
        return explicit_group.strip().lower()
    for raw_tag in tags:
        norm = raw_tag.strip().lower()
        if norm.startswith("group:"):
            candidate = norm.split(":", 1)[1].strip()
            if candidate:
                return candidate
        if norm in CANONICAL_DAG_GROUPS:
            return norm
    return "default"


class LogSourceStatus(str, Enum):
    """Status indicator required by AI Layer (C3) and Log Viewer."""

    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    EMPTY = "EMPTY"
    UNAVAILABLE = "UNAVAILABLE"


class DependencyType(str, Enum):
    """Cross-DAG dependency edge classifications for 3D Workspace."""

    DATASET = "dataset"
    TRIGGER = "trigger"
    SENSOR = "sensor"


class DeltaEventType(str, Enum):
    """Realtime state transition delta event types for Backend WebSocket Hub."""

    DAG_RUN_STATE_CHANGED = "DAG_RUN_STATE_CHANGED"
    TASK_INSTANCE_STATE_CHANGED = "TASK_INSTANCE_STATE_CHANGED"


class StrictContractModel(BaseModel):
    """Base contract enforcing Pydantic v2 strict validation."""

    model_config = ConfigDict(strict=True, extra="ignore")


class AirflowHealthStatus(StrictContractModel):
    is_healthy: bool
    status: str
    latency_ms: float
    api_version: str
    checked_at: UTCDateTime
    details: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class DagMetadataDTO(StrictContractModel):
    dag_id: str
    description: str | None = None
    is_paused: bool = False
    schedule: str | None = None
    tags: list[str] = Field(default_factory=list)
    owners: list[str] = Field(default_factory=list)
    owner: str | None = None
    group: str = "default"
    last_run: UTCDateTime | None = None
    next_run: UTCDateTime | None = None


class TaskMetadataDTO(StrictContractModel):
    dag_id: str
    task_id: str
    operator_type: str
    upstream_tasks: list[str] = Field(default_factory=list)
    downstream_tasks: list[str] = Field(default_factory=list)
    task_group: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class DagDependencyDTO(StrictContractModel):
    source_dag_id: str
    target_dag_id: str
    type: DependencyType
    via: str = ""


class DagRunDTO(StrictContractModel):
    dag_id: str
    run_id: str
    state: str
    logical_date: UTCDateTime | None = None
    start_date: UTCDateTime | None = None
    end_date: UTCDateTime | None = None
    conf: dict[str, Any] = Field(default_factory=dict)
    triggered_by: str | None = None


class TaskInstanceDTO(StrictContractModel):
    dag_id: str
    run_id: str
    task_id: str
    state: str
    start_date: UTCDateTime | None = None
    end_date: UTCDateTime | None = None
    duration: float | None = None
    try_number: int = 1
    log_reference: str | None = None


class TaskLogPayload(StrictContractModel):
    """On-demand bounded log response consumed by Log Viewer & AI Layer (C3)."""

    dag_id: str
    run_id: str
    task_id: str
    try_number: int
    content: str
    is_truncated: bool = False
    byte_length: int = 0
    source_status: LogSourceStatus
    retrieved_at: UTCDateTime
    error_detail: str | None = None


class CommandExecutionResult(StrictContractModel):
    """Normalized outcome of an Airflow control command forwarded by CommandService."""

    command: str
    dag_id: str
    run_id: str | None = None
    task_id: str | None = None
    accepted: bool
    status_code: int | None = None
    executed_at: UTCDateTime
    raw_response: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class TopologySnapshotDTO(StrictContractModel):
    """Complete static metadata bundle ready for DataNormalizer persistence."""

    dags: list[DagMetadataDTO] = Field(default_factory=list)
    tasks: list[TaskMetadataDTO] = Field(default_factory=list)
    dependencies: list[DagDependencyDTO] = Field(default_factory=list)
    synced_at: UTCDateTime


class StateDeltaEventDTO(StrictContractModel):
    """
    Delta payload emitted whenever a DAG Run or Task Instance changes execution state.
    Designed for direct broadcast by Backend Core's WebSocket Hub (target p95 <= 5s).
    """

    event_type: DeltaEventType
    dag_id: str
    run_id: str
    task_id: str | None = None
    old_state: str | None = None
    new_state: str
    try_number: int = 1
    emitted_at: UTCDateTime


class ExecutionHistoryFilter(StrictContractModel):
    """Query filter for paginated execution history lookup in Platform DB."""

    dag_id: str | None = None
    states: list[str] | None = None
    triggered_by: str | None = None
    since: UTCDateTime | None = None
    until: UTCDateTime | None = None
    limit: int = Field(default=20, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class DagExecutionStatsDTO(StrictContractModel):
    """Aggregated historical execution metrics for a specific DAG."""

    dag_id: str
    total_runs: int
    success_runs: int
    failed_runs: int
    running_runs: int
    success_rate: float
    avg_task_duration_sec: float | None = None
    max_task_duration_sec: float | None = None
    latest_run_id: str | None = None
    latest_state: str | None = None
    latest_logical_date: UTCDateTime | None = None


class SystemOverviewMetricsDTO(StrictContractModel):
    """Platform-wide operational summary powering UC-01 Dashboard & AI System Summary."""

    total_dags: int
    paused_dags: int
    running_dags: int
    failed_dags: int
    healthy_dags: int
    dags_by_group: dict[str, int] = Field(default_factory=dict)
    recent_failed_tasks: list[TaskInstanceDTO] = Field(default_factory=list)
    long_running_tasks: list[TaskInstanceDTO] = Field(default_factory=list)
    generated_at: UTCDateTime
