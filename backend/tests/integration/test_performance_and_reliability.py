from __future__ import annotations

from pathlib import Path
import sys

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from evaluation.benchmarks.sync_reliability_benchmark import (  # noqa: E402
    run_50_dag_sync_benchmark,
    run_fault_injection_suite,
)


@pytest.mark.asyncio
async def test_50_dag_sync_latency_meets_5s_p95_sla() -> None:
    metrics = await run_50_dag_sync_benchmark(iterations=8)
    assert metrics["dag_count"] == 50
    assert metrics["task_count"] == 250
    assert metrics["sla_passed"] is True
    assert metrics["operational_sync_p95_ms"] <= 5000.0
    assert metrics["total_delta_events_emitted"] > 0


@pytest.mark.asyncio
async def test_chaos_fault_injection_resilience() -> None:
    res = await run_fault_injection_suite()
    assert res["all_passed"] is True
