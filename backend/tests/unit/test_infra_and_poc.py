from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]


def test_docker_compose_and_env_example_alignment() -> None:
    compose_path = REPO_ROOT / "docker-compose.yml"
    env_example_path = REPO_ROOT / ".env.example"
    dockerfile_path = REPO_ROOT / "airflow" / "Dockerfile"

    assert compose_path.exists()
    assert env_example_path.exists()
    assert dockerfile_path.exists()

    compose_raw = compose_path.read_text(encoding="utf-8")
    compose_data = yaml.safe_load(compose_raw)
    services = compose_data.get("services", {})

    expected_services = {
        "platform-postgres",
        "airflow-postgres",
        "airflow-init",
        "airflow-apiserver",
        "airflow-scheduler",
        "airflow-dag-processor",
        "airflow-triggerer",
    }
    assert expected_services.issubset(set(services.keys()))

    env_keys = set(re.findall(r"^([A-Z0-9_]+)=", env_example_path.read_text(encoding="utf-8"), re.M))
    compose_vars = set(re.findall(r"(?<!\$)\$\{([A-Z0-9_]+)(?::-[^}]*)?\}", compose_raw))
    assert compose_vars - env_keys == set()


def test_failure_catalog_json_integrity() -> None:
    catalog_path = REPO_ROOT / "evaluation" / "scenarios" / "failure_catalog.json"
    assert catalog_path.exists()
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    scenario_ids = {s["scenario_id"] for s in data.get("scenarios", [])}
    assert scenario_ids == {"E-01", "E-02", "E-03", "E-04"}


@pytest.mark.asyncio
async def test_airflow_rest_api_poc_runner() -> None:
    poc_path = REPO_ROOT / "scripts" / "poc_airflow_api.py"
    spec = importlib.util.spec_from_file_location("poc_airflow_api", poc_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    report = await module.run_poc(mode="mock")
    assert report["all_passed"] is True
    assert len(report["checks"]) == 7


@pytest.mark.asyncio
async def test_prepare_demo_env_offline_seeder(tmp_path: Path) -> None:
    seeder_path = REPO_ROOT / "scripts" / "prepare_demo_env.py"
    spec = importlib.util.spec_from_file_location("prepare_demo_env", seeder_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    db_file = tmp_path / "demo_seed.sqlite3"
    summary = await module.prepare_demo_environment(
        mode="offline-seed",
        db_url=f"sqlite+aiosqlite:///{db_file}",
    )
    assert summary["ready"] is True
    assert summary["synced_dags"] == 35
    assert summary["failed_dags_seeded"] == 1
    assert set(summary["dags_by_group"].keys()) == {"ops", "sales", "finance", "reporting"}
