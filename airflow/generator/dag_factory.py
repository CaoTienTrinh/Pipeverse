"""
Pipeverse DAG Factory — Generates 20–50 realistic multi-layer Airflow 3.x DAGs
across the 4 canonical business groups (`ops`, `sales`, `finance`, `reporting`)
with guaranteed acyclic cross-DAG dependencies (`dataset` | `trigger` | `sensor`).
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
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

GROUPS_ORDERED: tuple[str, ...] = ("ops", "sales", "finance", "reporting")
START_DATE = datetime(2026, 11, 1, tzinfo=timezone.utc)

DOMAIN_TOPICS: dict[str, list[tuple[str, str, str]]] = {
    "ops": [
        ("infra_telemetry_ingest", "Collect cluster node CPU/RAM telemetry", "*/15 * * * *"),
        ("db_wal_archive_check", "Verify PostgreSQL WAL archive lag and integrity", "0 * * * *"),
        ("api_gateway_access_logs", "Parse API gateway access & error logs", "*/30 * * * *"),
        ("s3_lakehouse_compaction", "Compact small parquet files in raw zone", "0 1 * * *"),
        ("iam_role_audit_sync", "Sync IAM role bindings and service account usage", "0 2 * * *"),
        ("cloud_cost_collector", "Ingest daily cloud billing & compute cost metrics", "0 3 * * *"),
        ("data_quality_heartbeat", "Run platform-wide freshness & schema heartbeat", "*/20 * * * *"),
        ("backup_snapshot_verifier", "Validate nightly snapshot restore checksums", "0 4 * * *"),
        ("network_latency_probe", "Measure inter-zone RPC latency percentiles", "*/10 * * * *"),
        ("container_registry_scan", "Scan deployed container images for CVEs", "0 5 * * *"),
        ("secret_rotation_monitor", "Audit expiring TLS certs and API credentials", "0 6 * * *"),
        ("dlq_replay_sweeper", "Inspect and archive dead-letter queue events", "0 */4 * * *"),
    ],
    "sales": [
        ("pos_store_transactions", "Ingest brick-and-mortar POS store receipts", "0 * * * *"),
        ("crm_customer_360_sync", "Unify CRM contacts, tiers, and lifecycle status", "0 */2 * * *"),
        ("ecommerce_clickstream", "Sessionize web & mobile product funnel events", "*/30 * * * *"),
        ("cart_abandonment_scoring", "Compute real-time cart recovery propensity", "0 */3 * * *"),
        ("promo_campaign_attribution", "Attribute coupon conversions across channels", "0 2 * * *"),
        ("partner_marketplace_orders", "Sync B2B & marketplace partner order feeds", "0 */4 * * *"),
        ("inventory_stockout_sync", "Reconcile SKU warehouse stock vs open orders", "0 * * * *"),
        ("regional_quota_rollup", "Aggregate territory sales vs quarterly quotas", "0 5 * * *"),
        ("subscription_renewal_etl", "Track recurring SaaS contract renewals & upgrades", "0 1 * * *"),
        ("returns_rma_processing", "Process RMA returns and refund reason codes", "0 */6 * * *"),
        ("loyalty_points_ledger", "Calculate customer loyalty accruals & redemptions", "0 3 * * *"),
        ("lead_velocity_pipeline", "Score inbound B2B MQL-to-SQL conversion velocity", "0 4 * * *"),
    ],
    "finance": [
        ("ap_vendor_invoices", "Validate accounts payable vendor invoices & POs", "0 2 * * *"),
        ("ar_aging_receivables", "Bucket overdue customer receivables (30/60/90d)", "0 3 * * *"),
        ("fx_currency_rates_sync", "Pull daily central bank FX spot & forward rates", "0 0 * * *"),
        ("payroll_cost_accrual", "Allocate department headcount & payroll accruals", "0 4 * * 1"),
        ("revenue_recognition_asc606", "Compute deferred vs recognized revenue schedules", "0 5 * * *"),
        ("payment_fraud_screening", "Flag anomalous high-risk settlement transactions", "*/30 * * * *"),
        ("treasury_cashflow_forecast", "Project 13-week rolling liquidity & cash position", "0 6 * * *"),
        ("gross_margin_waterfall", "Calculate SKU-level COGS, freight, and net margin", "0 5 * * *"),
        ("tax_vat_reconciliation", "Reconcile regional VAT/GST collected vs remitted", "0 7 * * *"),
        ("capex_depreciation_run", "Compute monthly fixed-asset depreciation schedules", "0 1 1 * *"),
        ("intercompany_eliminations", "Eliminate inter-subsidiary transfer balances", "0 8 * * *"),
        ("chargeback_dispute_etl", "Track card processor chargebacks and win rates", "0 */6 * * *"),
    ],
    "reporting": [
        ("ceo_morning_scorecard", "Compile daily executive revenue & ops scorecard", "0 7 * * *"),
        ("regional_sales_leaderboard", "Publish territory manager ranking dashboard", "0 6 * * *"),
        ("sla_platform_reliability", "Report pipeline uptime, MTTR, and SLA adherence", "0 */4 * * *"),
        ("customer_churn_cohorts", "Build monthly retention & LTV cohort matrices", "0 8 * * *"),
        ("unit_economics_cockpit", "Combine CAC, payback period, and gross margin KPIs", "0 8 * * *"),
        ("supply_chain_fulfillment", "Monitor order-to-delivery lead times & backorders", "0 6 * * *"),
        ("cfo_monthly_board_pack", "Assemble consolidated P&L, balance sheet, cashflow", "0 9 * * *"),
        ("realtime_ops_wallboard", "Feed Noc/DataOps 3D status wallboard aggregates", "*/15 * * * *"),
        ("marketing_roas_overview", "Compare paid acquisition spend vs net new ARR", "0 7 * * *"),
        ("product_adoption_funnel", "Track feature activation across enterprise accounts", "0 8 * * *"),
        ("audit_compliance_digest", "Summarize RBAC actions and data access logs", "0 9 * * *"),
        ("finops_cloud_efficiency", "Correlate pipeline compute spend per GB processed", "0 7 * * *"),
    ],
}


@dataclass
class CrossDagSpec:
    source_dag_id: str
    target_dag_id: str
    dep_type: str  # 'dataset' | 'trigger' | 'sensor'
    via: str


@dataclass
class GeneratedDagBlueprint:
    dag_id: str
    group: str
    description: str
    schedule: str
    tags: list[str]
    tasks: list[dict[str, Any]]
    produced_assets: list[str] = field(default_factory=list)
    consumed_assets: list[str] = field(default_factory=list)
    triggers_dags: list[str] = field(default_factory=list)
    senses_dags: list[tuple[str, str]] = field(default_factory=list)


def _simulated_etl_step(dag_id: str, step: str, **_context: Any) -> dict[str, str]:
    return {"dag_id": dag_id, "step": step, "result": "ok"}


def build_mesh_blueprints(count: int = 32) -> tuple[list[GeneratedDagBlueprint], list[CrossDagSpec]]:
    """
    Create `count` deterministic DAG blueprints (20 <= count <= 50) distributed evenly
    across (`ops`, `sales`, `finance`, `reporting`) with strictly acyclic cross-layer links:
      ops -> sales -> finance -> reporting
    """
    if not (20 <= count <= 50):
        raise ValueError(f"DAG count must be between 20 and 50 (got {count})")

    per_group = count // 4
    remainder = count % 4

    grouped_blueprints: dict[str, list[GeneratedDagBlueprint]] = {g: [] for g in GROUPS_ORDERED}

    for g_idx, group in enumerate(GROUPS_ORDERED):
        target_n = per_group + (1 if g_idx < remainder else 0)
        catalog = DOMAIN_TOPICS[group]

        for i in range(target_n):
            base_slug, desc, cron_sched = catalog[i % len(catalog)]
            suffix = "" if i < len(catalog) else f"_v{i // len(catalog) + 1}"
            dag_id = f"{group}_{base_slug}{suffix}"
            asset_uri = f"pipeverse://{group}/{base_slug}{suffix}"

            # Diamond / branching 5-task internal topology for rich 3D node-edge rendering
            tasks = [
                {"task_id": "ingest_source", "downstream": ["validate_quality", "enrich_reference"]},
                {"task_id": "validate_quality", "downstream": ["transform_curated"]},
                {"task_id": "enrich_reference", "downstream": ["transform_curated"]},
                {"task_id": "transform_curated", "downstream": ["publish_mart"]},
                {"task_id": "publish_mart", "downstream": []},
            ]

            bp = GeneratedDagBlueprint(
                dag_id=dag_id,
                group=group,
                description=desc,
                schedule=cron_sched,
                tags=[group, f"tier:{g_idx + 1}", "generated-mesh"],
                tasks=tasks,
                produced_assets=[asset_uri],
            )
            grouped_blueprints[group].append(bp)

    cross_edges: list[CrossDagSpec] = []

    # Wire strictly acyclic inter-layer edges: ops (0) -> sales (1) -> finance (2) -> reporting (3)
    layer_pairs = [
        ("ops", "sales"),
        ("sales", "finance"),
        ("finance", "reporting"),
    ]
    for src_group, tgt_group in layer_pairs:
        src_list = grouped_blueprints[src_group]
        tgt_list = grouped_blueprints[tgt_group]
        for idx, tgt_bp in enumerate(tgt_list):
            src_bp = src_list[idx % len(src_list)]
            mode = idx % 3
            if mode == 0:
                # Dataset / Asset dependency
                asset_uri = src_bp.produced_assets[0]
                tgt_bp.consumed_assets.append(asset_uri)
                cross_edges.append(
                    CrossDagSpec(
                        source_dag_id=src_bp.dag_id,
                        target_dag_id=tgt_bp.dag_id,
                        dep_type="dataset",
                        via=asset_uri,
                    )
                )
            elif mode == 1:
                # TriggerDagRunOperator dependency
                src_bp.triggers_dags.append(tgt_bp.dag_id)
                cross_edges.append(
                    CrossDagSpec(
                        source_dag_id=src_bp.dag_id,
                        target_dag_id=tgt_bp.dag_id,
                        dep_type="trigger",
                        via=f"trigger_{tgt_bp.dag_id}",
                    )
                )
            else:
                # ExternalTaskSensor dependency
                tgt_bp.senses_dags.append((src_bp.dag_id, "publish_mart"))
                cross_edges.append(
                    CrossDagSpec(
                        source_dag_id=src_bp.dag_id,
                        target_dag_id=tgt_bp.dag_id,
                        dep_type="sensor",
                        via=f"{src_bp.dag_id}.publish_mart",
                    )
                )

    flat_blueprints = [bp for g in GROUPS_ORDERED for bp in grouped_blueprints[g]]
    return flat_blueprints, cross_edges


def instantiate_airflow_dags(count: int = 32) -> dict[str, DAG]:
    """Build live Airflow `DAG` objects from deterministic blueprints."""
    blueprints, _ = build_mesh_blueprints(count=count)
    dags: dict[str, DAG] = {}

    for bp in blueprints:
        schedule_obj: Any = (
            [Asset(uri) for uri in bp.consumed_assets]
            if bp.consumed_assets
            else bp.schedule
        )
        with DAG(
            dag_id=bp.dag_id,
            description=bp.description,
            schedule=schedule_obj,
            start_date=START_DATE,
            catchup=False,
            tags=bp.tags,
            default_args={"owner": f"{bp.group}-team", "retries": 1},
        ) as dag:
            op_map: dict[str, Any] = {}
            for t_spec in bp.tasks:
                tid = t_spec["task_id"]
                inlets = [Asset(u) for u in bp.consumed_assets] if tid == "ingest_source" else None
                outlets = [Asset(u) for u in bp.produced_assets] if tid == "publish_mart" else None
                op_map[tid] = PythonOperator(
                    task_id=tid,
                    python_callable=_simulated_etl_step,
                    op_kwargs={"dag_id": bp.dag_id, "step": tid},
                    inlets=inlets,
                    outlets=outlets,
                )

            for t_spec in bp.tasks:
                src_op = op_map[t_spec["task_id"]]
                for down_id in t_spec["downstream"]:
                    src_op >> op_map[down_id]

            # Attach upstream ExternalTaskSensors if configured
            for src_dag_id, src_task_id in bp.senses_dags:
                sensor = ExternalTaskSensor(
                    task_id=f"wait_{src_dag_id}",
                    external_dag_id=src_dag_id,
                    external_task_id=src_task_id,
                    poke_interval=30,
                    timeout=600,
                    mode="reschedule",
                )
                sensor >> op_map["ingest_source"]

            # Attach downstream TriggerDagRunOperators if configured
            for tgt_dag_id in bp.triggers_dags:
                trig = TriggerDagRunOperator(
                    task_id=f"trigger_{tgt_dag_id}",
                    trigger_dag_id=tgt_dag_id,
                    wait_for_completion=False,
                    reset_dag_run=True,
                )
                op_map["publish_mart"] >> trig

        dags[bp.dag_id] = dag

    return dags


def export_topology_manifest(output_path: Path, count: int = 32) -> Path:
    blueprints, edges = build_mesh_blueprints(count=count)
    manifest = {
        "generated_count": len(blueprints),
        "groups": {
            g: [bp.dag_id for bp in blueprints if bp.group == g] for g in GROUPS_ORDERED
        },
        "dags": [asdict(bp) for bp in blueprints],
        "cross_dag_dependencies": [asdict(e) for e in edges],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeverse Enterprise DAG Mesh Factory")
    parser.add_argument(
        "--count",
        type=int,
        default=32,
        help="Number of generated DAGs (20..50, default 32 + 3 core = 35 total)",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=AIRFLOW_ROOT / "generator" / "topology_manifest.json",
        help="Output path for JSON topology manifest",
    )
    args = parser.parse_args()
    out = export_topology_manifest(args.manifest, count=args.count)
    print(f"Exported {args.count} generated DAG blueprints to {out}")


if __name__ == "__main__":
    main()
