from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.db.base import Base, ensure_utc, utc_now

# Portable JSON column: uses native JSONB on PostgreSQL and JSON on SQLite tests
JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class DagModel(Base):
    """
    Normalized static metadata for an Apache Airflow DAG.
    Note: Execution states belong exclusively to DagRunModel / TaskInstanceModel.
    """

    __tablename__ = "dags"

    dag_id: Mapped[str] = mapped_column(String(250), primary_key=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    schedule: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSONVariant, nullable=False, default=list)
    owner: Mapped[str | None] = mapped_column(String(255), nullable=True)
    group: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="default",
        index=True,
    )
    last_run: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_run: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    tasks: Mapped[list[TaskModel]] = relationship(
        "TaskModel",
        back_populates="dag",
        cascade="all, delete-orphan",
    )
    runs: Mapped[list[DagRunModel]] = relationship(
        "DagRunModel",
        back_populates="dag",
        cascade="all, delete-orphan",
    )

    @validates("last_run", "next_run", "updated_at")
    def _validate_utc(self, _key: str, value: datetime | None) -> datetime | None:
        return ensure_utc(value)


class TaskModel(Base):
    """
    Normalized static structure of a Task inside a DAG.
    Composite PK: (dag_id, task_id). Does NOT store runtime execution state.
    """

    __tablename__ = "tasks"

    dag_id: Mapped[str] = mapped_column(
        String(250),
        ForeignKey("dags.dag_id", ondelete="CASCADE"),
        primary_key=True,
    )
    task_id: Mapped[str] = mapped_column(String(250), primary_key=True)
    operator_type: Mapped[str] = mapped_column(String(255), nullable=False)
    upstream_tasks: Mapped[list[str]] = mapped_column(
        JSONVariant,
        nullable=False,
        default=list,
    )
    downstream_tasks: Mapped[list[str]] = mapped_column(
        JSONVariant,
        nullable=False,
        default=list,
    )
    # Mapped to SQL column 'metadata' (avoiding SQLAlchemy Base.metadata clash)
    task_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata",
        JSONVariant,
        nullable=False,
        default=dict,
    )

    dag: Mapped[DagModel] = relationship("DagModel", back_populates="tasks")


class DagRunModel(Base):
    """
    Dynamic execution record for a DAG run (uses Airflow 3 logical_date).
    Composite PK: (dag_id, run_id) so identical cron run_ids across DAGs never collide.
    """

    __tablename__ = "dag_runs"
    __table_args__ = (
        Index("ix_dag_runs_dag_id_state", "dag_id", "state"),
        Index("ix_dag_runs_logical_date", "logical_date"),
    )

    dag_id: Mapped[str] = mapped_column(
        String(250),
        ForeignKey("dags.dag_id", ondelete="CASCADE"),
        primary_key=True,
    )
    run_id: Mapped[str] = mapped_column(String(250), primary_key=True)
    state: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    logical_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    start_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    end_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    conf: Mapped[dict[str, Any]] = mapped_column(
        JSONVariant,
        nullable=False,
        default=dict,
    )
    triggered_by: Mapped[str | None] = mapped_column(String(100), nullable=True)

    dag: Mapped[DagModel] = relationship("DagModel", back_populates="runs")
    task_instances: Mapped[list[TaskInstanceModel]] = relationship(
        "TaskInstanceModel",
        back_populates="dag_run",
        cascade="all, delete-orphan",
    )

    @validates("logical_date", "start_date", "end_date")
    def _validate_utc(self, _key: str, value: datetime | None) -> datetime | None:
        return ensure_utc(value)


class TaskInstanceModel(Base):
    """
    Dynamic runtime state of a Task within a specific DAG Run.
    Raw logs are NOT stored here (on-demand pull only); only log_reference is stored.
    """

    __tablename__ = "task_instances"
    __table_args__ = (
        ForeignKeyConstraint(
            ["dag_id", "run_id"],
            ["dag_runs.dag_id", "dag_runs.run_id"],
            ondelete="CASCADE",
            name="fk_task_instances_dag_run",
        ),
        Index("ix_task_instances_dag_id_run_id", "dag_id", "run_id"),
        Index("ix_task_instances_dag_id_state", "dag_id", "state"),
    )

    dag_id: Mapped[str] = mapped_column(String(250), primary_key=True)
    run_id: Mapped[str] = mapped_column(String(250), primary_key=True)
    task_id: Mapped[str] = mapped_column(String(250), primary_key=True)
    state: Mapped[str] = mapped_column(String(50), nullable=False)
    start_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    end_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    try_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    log_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)

    dag_run: Mapped[DagRunModel] = relationship(
        "DagRunModel",
        back_populates="task_instances",
    )

    @validates("start_date", "end_date")
    def _validate_utc(self, _key: str, value: datetime | None) -> datetime | None:
        return ensure_utc(value)


class DagDependencyModel(Base):
    """
    Cross-DAG dependency edges used by 3D Workspace to render inter-layer connections.
    Supported types: 'dataset' | 'trigger' | 'sensor'.
    """

    __tablename__ = "dag_dependencies"
    __table_args__ = (
        CheckConstraint(
            "type IN ('dataset', 'trigger', 'sensor')",
            name="ck_dag_dependencies_type",
        ),
        UniqueConstraint(
            "source_dag_id",
            "target_dag_id",
            "type",
            "via",
            name="uq_dag_dependencies_edge",
        ),
        Index("ix_dag_dependencies_source_target", "source_dag_id", "target_dag_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_dag_id: Mapped[str] = mapped_column(String(250), nullable=False, index=True)
    target_dag_id: Mapped[str] = mapped_column(String(250), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    via: Mapped[str] = mapped_column(String(500), nullable=False, default="")
