"""
Dynamic DAG loader registering 32 generated enterprise DAGs across
`ops`, `sales`, `finance`, and `reporting` (total 35 DAGs alongside `core_demo_pipelines.py`).
Override count via `PIPEVERSE_GENERATED_DAG_COUNT` (20..50).
"""
from __future__ import annotations

import os
from pathlib import Path
import sys

AIRFLOW_ROOT = Path(__file__).resolve().parents[1]
if str(AIRFLOW_ROOT) not in sys.path:
    sys.path.insert(0, str(AIRFLOW_ROOT))

from generator.dag_factory import instantiate_airflow_dags  # noqa: E402

_RAW_COUNT = int(os.getenv("PIPEVERSE_GENERATED_DAG_COUNT", "32"))
_SAFE_COUNT = max(20, min(50, _RAW_COUNT))

GENERATED_DAGS = instantiate_airflow_dags(count=_SAFE_COUNT)
globals().update(GENERATED_DAGS)
