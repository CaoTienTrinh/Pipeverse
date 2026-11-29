from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.integration import AirflowAdapter, IntegrationFacade
from app.schemas.integration import (
    DeltaEventType,
    ExecutionHistoryFilter,
    LogSourceStatus,
)
from tests.integration.conftest import StatefulAirflow3ClusterMock


@pytest.mark.asyncio
async def test_golden_demo_e2e_35_dags_failure_diagnosis_and_retry_recovery(
    cluster_mock: StatefulAirflow3ClusterMock,
    migrated_session_factory: async_sessionmaker[AsyncSession],
    integration_settings: Settings,
) -> None:
    """
    End-to-End Integration Test covering MGT-02 Golden Demo Spine:
      1. Sync 35 DAGs (3 core + 32 factory mesh) across 4 business groups & 3 cross-DAG edge types
      2. Trigger `sales_etl` with E-01 schema error -> capture WebSocket delta events
      3. Inspect Dashboard overview metrics & AI Layer C3 context/logs (including E-02 secret leak)
      4. Fix E-01 & execute Retry (`clearTaskInstances`) -> capture recovery delta (`failed -> success`)
      5. Verify paginated ExecutionHistoryRepository & reliability stats
    """
    adapter = AirflowAdapter(integration_settings, transport=cluster_mock.build_transport())
    facade = IntegrationFacade(
        adapter=adapter,
        session_factory=migrated_session_factory,
        settings=integration_settings,
    )

    try:
        # 1. Health & Full 35-DAG Topology Sync
        health = await facade.check_orchestrator_health()
        assert health.is_healthy is True

        snapshot = await facade.sync_topology_once()
        assert len(snapshot.dags) == 35  # 3 core + 32 generated

        async with migrated_session_factory() as session:
            topo_3d = await facade.history.get_3d_workspace_topology(session)
            assert len(topo_3d["dags"]) == 35
            assert len(topo_3d["tasks"]) > 150
            dep_types = {d["type"] for d in topo_3d["dependencies"]}
            assert dep_types == {"dataset", "trigger", "sensor"}

        # 2. Trigger `sales_etl` with E-01 error & sync operational state
        trig_e01 = await facade.trigger_pipeline("sales_etl", conf={"inject_error": "E-01"})
        assert trig_e01.accepted is True
        e01_run_id = trig_e01.run_id
        assert e01_run_id is not None

        deltas_fail = await facade.sync_operational_once(force_all=True)
        assert any(
            d.event_type == DeltaEventType.TASK_INSTANCE_STATE_CHANGED
            and d.task_id == "validate_sales"
            and d.new_state == "failed"
            for d in deltas_fail
        )
        assert any(
            d.task_id == "transform_sales" and d.new_state == "upstream_failed"
            for d in deltas_fail
        )

        # 3. Verify Dashboard Overview & AI Layer (C3) Evidence Retrieval
        async with migrated_session_factory() as session:
            overview = await facade.history.get_system_overview_metrics(session)
            assert overview.total_dags == 35
            assert overview.failed_dags == 1
            assert set(overview.dags_by_group.keys()) == {"ops", "sales", "finance", "reporting"}
            assert any(ti.task_id == "validate_sales" for ti in overview.recent_failed_tasks)

            ai_topo = await facade.history.get_dag_topology_for_ai(session, "sales_etl")
            assert "validate_sales" in ai_topo["tasks"]
            assert ai_topo["tasks"]["validate_sales"]["upstream_task_ids"] == ["extract_sales"]

            ai_detail = await facade.history.get_task_instance_detail_for_ai(
                session,
                dag_id="sales_etl",
                task_id="validate_sales",
                run_id=e01_run_id,
                log_fetcher=facade.fetcher,
            )
            assert ai_detail["state"] == "failed"
            assert ai_detail["source_status"] == LogSourceStatus.SUCCESS.value
            assert "[E-01]" in ai_detail["log"]
            assert "twelve_hundred_usd" in ai_detail["log"]

        # 4. Fix E-01 & execute Retry (`clear_task_instance`) -> verify recovery delta
        cluster_mock.e01_fixed = True
        retry_res = await facade.retry_task_instance("sales_etl", e01_run_id, "validate_sales")
        assert retry_res.accepted is True

        deltas_recovered = await facade.sync_operational_once(force_all=True)
        assert any(
            d.event_type == DeltaEventType.DAG_RUN_STATE_CHANGED
            and d.run_id == e01_run_id
            and d.old_state == "failed"
            and d.new_state == "success"
            for d in deltas_recovered
        )
        assert any(
            d.event_type == DeltaEventType.TASK_INSTANCE_STATE_CHANGED
            and d.task_id == "validate_sales"
            and d.old_state == "failed"
            and d.new_state == "success"
            and d.try_number == 2
            for d in deltas_recovered
        )

        # 5. Also verify E-02 DB credential leak log capture & Pause/History pagination
        trig_e02 = await facade.trigger_pipeline("sales_etl", conf={"inject_error": "E-02"})
        assert trig_e02.run_id is not None
        await facade.sync_operational_once(force_all=True)
        e02_log = await facade.get_task_log("sales_etl", trig_e02.run_id, "load_sales", 1)
        assert "postgres://pipeverse_etl:SuperSecretProdPass2026!" in e02_log.content

        pause_cmd = await facade.set_pipeline_paused("sales_etl", is_paused=True)
        assert pause_cmd.accepted is True

        async with migrated_session_factory() as session:
            runs_page, total_runs = await facade.history.list_execution_history(
                session, ExecutionHistoryFilter(dag_id="sales_etl", limit=10, offset=0)
            )
            assert total_runs == 2
            assert len(runs_page) == 2

            stats = await facade.history.get_dag_execution_stats(session, "sales_etl")
            assert stats.total_runs == 2
            assert stats.success_runs == 1
            assert stats.failed_runs == 1
            assert stats.success_rate == 50.0
    finally:
        await facade.aclose()
