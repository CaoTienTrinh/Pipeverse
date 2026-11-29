from __future__ import annotations

from pathlib import Path
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
AIRFLOW_DIR = REPO_ROOT / "airflow"
for p in (str(REPO_ROOT), str(AIRFLOW_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from airflow.dags import core_demo_pipelines  # noqa: E402
from airflow.failure_cases.scenarios import (  # noqa: E402
    run_extract_sales,
    run_load_sales,
    run_transform_sales,
    run_validate_sales,
    write_sales_csv,
)
from airflow.failure_cases.toggle_failure import (  # noqa: E402
    reset_all_scenarios,
    set_scenario_state,
)
from airflow.generator.dag_factory import (  # noqa: E402
    GROUPS_ORDERED,
    build_mesh_blueprints,
    export_topology_manifest,
    instantiate_airflow_dags,
)


def test_dag_factory_generates_valid_acyclic_4_group_mesh(tmp_path: Path) -> None:
    blueprints, cross_edges = build_mesh_blueprints(count=32)
    assert len(blueprints) == 32

    groups_seen = {bp.group for bp in blueprints}
    assert groups_seen == set(GROUPS_ORDERED)

    # Every DAG must carry group tags for 3D layer clustering
    for bp in blueprints:
        assert bp.group in bp.tags

    # All 3 cross-DAG dependency types must exist across the mesh
    dep_types = {e.dep_type for e in cross_edges}
    assert dep_types == {"dataset", "trigger", "sensor"}

    # Verify DAG-level graph is strictly acyclic (topological order follows layer rank)
    rank = {g: i for i, g in enumerate(GROUPS_ORDERED)}
    bp_by_id = {bp.dag_id: bp for bp in blueprints}
    for edge in cross_edges:
        assert rank[bp_by_id[edge.source_dag_id].group] < rank[bp_by_id[edge.target_dag_id].group]

    dags = instantiate_airflow_dags(count=32)
    assert len(dags) == 32

    manifest_file = export_topology_manifest(tmp_path / "manifest.json", count=32)
    assert manifest_file.exists()


def test_core_demo_pipelines_structure() -> None:
    sales_dag = core_demo_pipelines.sales_etl_dag
    finance_dag = core_demo_pipelines.finance_report_dag
    reporting_dag = core_demo_pipelines.reporting_dashboard_dag

    assert "sales" in sales_dag.tags
    assert "finance" in finance_dag.tags
    assert "reporting" in reporting_dag.tags

    sales_task_ids = {t.task_id for t in sales_dag.tasks}
    assert {"extract_sales", "validate_sales", "transform_sales", "load_sales", "trigger_finance_report"} == sales_task_ids


def test_failure_scenarios_e01_to_e04_and_fix_retry_flow(tmp_path: Path) -> None:
    csv_file = tmp_path / "sales_orders.csv"
    flags_file = tmp_path / "demo_flags.json"

    # Clean baseline succeeds across all 4 stages
    reset_all_scenarios(flags_path=flags_file, csv_path=csv_file)
    assert run_extract_sales(csv_path=csv_file, flags_path=flags_file)["record_count"] == 5
    assert run_validate_sales(csv_path=csv_file, flags_path=flags_file)["validated_rows"] == 5
    assert run_transform_sales(flags_path=flags_file)["status"] == "transformed"
    assert run_load_sales(flags_path=flags_file)["published_asset"] == "pipeverse://warehouse/clean_sales"

    # E-01: Corrupt CSV column 'amount' -> fails with clear line & value evidence -> fix file -> Retry succeeds!
    set_scenario_state("E-01", True, flags_path=flags_file, csv_path=csv_file)
    with pytest.raises(ValueError, match=r"\[E-01\].*twelve_hundred_usd"):
        run_validate_sales(csv_path=csv_file, flags_path=flags_file)

    # Fix E-01 and simulate Retry
    set_scenario_state("E-01", False, flags_path=flags_file, csv_path=csv_file)
    retry_result = run_validate_sales(csv_path=csv_file, flags_path=flags_file)
    assert retry_result["validated_rows"] == 5
    assert retry_result["total_amount"] == 4144.75

    # E-02: Leak postgres://user:password@host:5432/db in error message for AI Masker testing
    with pytest.raises(ConnectionError, match=r"postgres://pipeverse_etl:SuperSecretProdPass2026!@"):
        run_load_sales(flags_path=flags_file, conf={"inject_error": "E-02"})

    # E-03: Task execution timeout / SLA exceedance
    with pytest.raises(TimeoutError, match=r"\[E-03\]"):
        run_transform_sales(
            flags_path=flags_file,
            max_sla_seconds=10.0,
            conf={"inject_error": "E-03", "e03_sleep_sec": 0.01},
        )

    # E-04: Upstream extraction failure (causes downstream tasks to become upstream_failed)
    with pytest.raises(RuntimeError, match=r"\[E-04\]"):
        run_extract_sales(
            csv_path=csv_file,
            flags_path=flags_file,
            conf={"inject_error": "E-04"},
        )

    # Ensure write_sales_csv helper works directly
    write_sales_csv(corrupt_e01=False, csv_path=csv_file)
    assert csv_file.exists()
