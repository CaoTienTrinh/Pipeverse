"""
Pipeverse Core Demo Pipelines (`sales_etl` -> `finance_report` -> `reporting_dashboard`).
Demonstrates:
  - Main operational spine & failure cases E-01, E-02, E-03, E-04
  - All 3 cross-DAG dependency types (`dataset`, `trigger`, `sensor`) for 3D Workspace
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from typing import Any

AIRFLOW_ROOT = Path(__file__).resolve().parents[1]
if str(AIRFLOW_ROOT) not in sys.path:
    sys.path.insert(0, str(AIRFLOW_ROOT))

from dags._airflow_compat import (  # noqa: E402
    Asset,
    DAG,
    ExternalTaskSensor,
    PythonOperator,
    TriggerDagRunOperator,
)
from failure_cases.scenarios import (  # noqa: E402
    run_extract_sales,
    run_load_sales,
    run_transform_sales,
    run_validate_sales,
)

CLEAN_SALES_ASSET = Asset("pipeverse://warehouse/clean_sales")
FINANCE_SUMMARY_ASSET = Asset("pipeverse://mart/finance_summary")

DEFAULT_ARGS: dict[str, Any] = {
    "owner": "pipeverse-de",
    "retries": 0,
}
START_DATE = datetime(2026, 11, 1, tzinfo=timezone.utc)


def _noop_stage(stage_name: str, ** _context: Any) -> dict[str, str]:
    return {"stage": stage_name, "status": "ok"}


# ==============================================================================
# 1. Primary Demo DAG: `sales_etl` (Group: sales)
# ==============================================================================
with DAG(
    dag_id="sales_etl",
    description="Core Sales ETL pipeline with toggleable failure cases E-01..E-04",
    schedule="0 */6 * * *",
    start_date=START_DATE,
    catchup=False,
    tags=["sales", "core-demo", "p0"],
    default_args=DEFAULT_ARGS,
) as sales_etl_dag:
    extract_sales = PythonOperator(
        task_id="extract_sales",
        python_callable=run_extract_sales,
    )
    validate_sales = PythonOperator(
        task_id="validate_sales",
        python_callable=run_validate_sales,
    )
    transform_sales = PythonOperator(
        task_id="transform_sales",
        python_callable=run_transform_sales,
        execution_timeout=timedelta(seconds=20),
    )
    load_sales = PythonOperator(
        task_id="load_sales",
        python_callable=run_load_sales,
        outlets=[CLEAN_SALES_ASSET],
    )
    trigger_finance_report = TriggerDagRunOperator(
        task_id="trigger_finance_report",
        trigger_dag_id="finance_report",
        wait_for_completion=False,
        reset_dag_run=True,
    )

    extract_sales >> validate_sales >> transform_sales >> load_sales >> trigger_finance_report


# ==============================================================================
# 2. Cross-DAG Downstream Mart: `finance_report` (Group: finance)
# ==============================================================================
with DAG(
    dag_id="finance_report",
    description="Financial reconciliation & ledger reporting fed by sales_etl",
    schedule=[CLEAN_SALES_ASSET],
    start_date=START_DATE,
    catchup=False,
    tags=["finance", "core-demo", "p0"],
    default_args=DEFAULT_ARGS,
) as finance_report_dag:
    wait_sales_settlement = ExternalTaskSensor(
        task_id="wait_sales_settlement",
        external_dag_id="sales_etl",
        external_task_id="load_sales",
        poke_interval=15,
        timeout=300,
        mode="reschedule",
    )
    reconcile_ledger = PythonOperator(
        task_id="reconcile_ledger",
        python_callable=_noop_stage,
        op_kwargs={"stage_name": "reconcile_ledger"},
        inlets=[CLEAN_SALES_ASSET],
    )
    compute_tax_provisions = PythonOperator(
        task_id="compute_tax_provisions",
        python_callable=_noop_stage,
        op_kwargs={"stage_name": "compute_tax_provisions"},
    )
    publish_finance_statement = PythonOperator(
        task_id="publish_finance_statement",
        python_callable=_noop_stage,
        op_kwargs={"stage_name": "publish_finance_statement"},
        outlets=[FINANCE_SUMMARY_ASSET],
    )

    wait_sales_settlement >> reconcile_ledger >> compute_tax_provisions >> publish_finance_statement


# ==============================================================================
# 3. Cross-DAG Executive BI Layer: `reporting_dashboard` (Group: reporting)
# ==============================================================================
with DAG(
    dag_id="reporting_dashboard",
    description="Executive BI & 3D KPI aggregation consuming curated sales and finance marts",
    schedule=[CLEAN_SALES_ASSET, FINANCE_SUMMARY_ASSET],
    start_date=START_DATE,
    catchup=False,
    tags=["reporting", "core-demo", "p0"],
    default_args=DEFAULT_ARGS,
) as reporting_dashboard_dag:
    aggregate_exec_kpis = PythonOperator(
        task_id="aggregate_exec_kpis",
        python_callable=_noop_stage,
        op_kwargs={"stage_name": "aggregate_exec_kpis"},
        inlets=[CLEAN_SALES_ASSET, FINANCE_SUMMARY_ASSET],
    )
    build_3d_metrics_cube = PythonOperator(
        task_id="build_3d_metrics_cube",
        python_callable=_noop_stage,
        op_kwargs={"stage_name": "build_3d_metrics_cube"},
    )
    refresh_bi_cache = PythonOperator(
        task_id="refresh_bi_cache",
        python_callable=_noop_stage,
        op_kwargs={"stage_name": "refresh_bi_cache"},
    )

    aggregate_exec_kpis >> build_3d_metrics_cube >> refresh_bi_cache
