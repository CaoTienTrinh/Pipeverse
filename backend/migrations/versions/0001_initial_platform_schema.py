"""Initial normalized Pipeverse Platform schema (5 core tables).

Revision ID: 0001_initial_platform_schema
Revises: None
Create Date: 2026-11-25 19:30:00+00:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_platform_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONVariant = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    # 1. dags — Static DAG metadata
    op.create_table(
        "dags",
        sa.Column("dag_id", sa.String(length=250), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_paused", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("schedule", sa.String(length=255), nullable=True),
        sa.Column("tags", JSONVariant, nullable=False),
        sa.Column("owner", sa.String(length=255), nullable=True),
        sa.Column("group", sa.String(length=100), nullable=False, server_default="default"),
        sa.Column("last_run", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_run", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("dag_id", name="pk_dags"),
    )
    op.create_index("ix_dags_group", "dags", ["group"], unique=False)

    # 2. tasks — Static Task graph metadata (Composite PK: dag_id, task_id; NO runtime state)
    op.create_table(
        "tasks",
        sa.Column("dag_id", sa.String(length=250), nullable=False),
        sa.Column("task_id", sa.String(length=250), nullable=False),
        sa.Column("operator_type", sa.String(length=255), nullable=False),
        sa.Column("upstream_tasks", JSONVariant, nullable=False),
        sa.Column("downstream_tasks", JSONVariant, nullable=False),
        sa.Column("metadata", JSONVariant, nullable=False),
        sa.ForeignKeyConstraint(["dag_id"], ["dags.dag_id"], name="fk_tasks_dag_id", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("dag_id", "task_id", name="pk_tasks"),
    )

    # 3. dag_runs — Dynamic DAG executions (Airflow 3 logical_date)
    op.create_table(
        "dag_runs",
        sa.Column("dag_id", sa.String(length=250), nullable=False),
        sa.Column("run_id", sa.String(length=250), nullable=False),
        sa.Column("state", sa.String(length=50), nullable=False),
        sa.Column("logical_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("start_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("conf", JSONVariant, nullable=False),
        sa.Column("triggered_by", sa.String(length=100), nullable=True),
        sa.ForeignKeyConstraint(["dag_id"], ["dags.dag_id"], name="fk_dag_runs_dag_id", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("dag_id", "run_id", name="pk_dag_runs"),
    )
    op.create_index("ix_dag_runs_state", "dag_runs", ["state"], unique=False)
    op.create_index("ix_dag_runs_dag_id_state", "dag_runs", ["dag_id", "state"], unique=False)
    op.create_index("ix_dag_runs_logical_date", "dag_runs", ["logical_date"], unique=False)

    # 4. task_instances — Dynamic Task runtime state per run_id (On-demand log_reference only)
    op.create_table(
        "task_instances",
        sa.Column("dag_id", sa.String(length=250), nullable=False),
        sa.Column("run_id", sa.String(length=250), nullable=False),
        sa.Column("task_id", sa.String(length=250), nullable=False),
        sa.Column("state", sa.String(length=50), nullable=False),
        sa.Column("start_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration", sa.Float(), nullable=True),
        sa.Column("try_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("log_reference", sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(
            ["dag_id", "run_id"],
            ["dag_runs.dag_id", "dag_runs.run_id"],
            name="fk_task_instances_dag_run",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("dag_id", "run_id", "task_id", name="pk_task_instances"),
    )
    op.create_index(
        "ix_task_instances_dag_id_run_id",
        "task_instances",
        ["dag_id", "run_id"],
        unique=False,
    )
    op.create_index(
        "ix_task_instances_dag_id_state",
        "task_instances",
        ["dag_id", "state"],
        unique=False,
    )

    # 5. dag_dependencies — Cross-DAG dependency edges for 3D inter-layer links
    op.create_table(
        "dag_dependencies",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_dag_id", sa.String(length=250), nullable=False),
        sa.Column("target_dag_id", sa.String(length=250), nullable=False),
        sa.Column("type", sa.String(length=50), nullable=False),
        sa.Column("via", sa.String(length=500), nullable=False, server_default=""),
        sa.CheckConstraint(
            "type IN ('dataset', 'trigger', 'sensor')",
            name="ck_dag_dependencies_type",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_dag_dependencies"),
        sa.UniqueConstraint(
            "source_dag_id",
            "target_dag_id",
            "type",
            "via",
            name="uq_dag_dependencies_edge",
        ),
    )
    op.create_index("ix_dag_dependencies_source_dag_id", "dag_dependencies", ["source_dag_id"], unique=False)
    op.create_index("ix_dag_dependencies_target_dag_id", "dag_dependencies", ["target_dag_id"], unique=False)
    op.create_index(
        "ix_dag_dependencies_source_target",
        "dag_dependencies",
        ["source_dag_id", "target_dag_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_dag_dependencies_source_target", table_name="dag_dependencies")
    op.drop_index("ix_dag_dependencies_target_dag_id", table_name="dag_dependencies")
    op.drop_index("ix_dag_dependencies_source_dag_id", table_name="dag_dependencies")
    op.drop_table("dag_dependencies")

    op.drop_index("ix_task_instances_dag_id_state", table_name="task_instances")
    op.drop_index("ix_task_instances_dag_id_run_id", table_name="task_instances")
    op.drop_table("task_instances")

    op.drop_index("ix_dag_runs_logical_date", table_name="dag_runs")
    op.drop_index("ix_dag_runs_dag_id_state", table_name="dag_runs")
    op.drop_index("ix_dag_runs_state", table_name="dag_runs")
    op.drop_table("dag_runs")

    op.drop_table("tasks")

    op.drop_index("ix_dags_group", table_name="dags")
    op.drop_table("dags")
