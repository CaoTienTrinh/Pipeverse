"""YAML configuration & Data Contract loader."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

# .../HKDN/dataengineer/src/dataengineer/common/config_loader.py -> parents[4] is repo root
PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CONTRACT_PATH = PROJECT_ROOT / "dataengineer" / "configs" / "contract.yaml"


def resolve_repo_path(path_like: str | Path) -> Path:
    p = Path(path_like)
    return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()


def load_yaml(path_like: str | Path) -> dict[str, Any]:
    target = resolve_repo_path(path_like)
    if not target.exists():
        raise FileNotFoundError(f"Configuration file not found: {target}")
    with target.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data or {}


def load_contract(contract_path: str | Path | None = None) -> dict[str, Any]:
    return load_yaml(contract_path or DEFAULT_CONTRACT_PATH)


def get_storage_path(contract: dict[str, Any], key: str, *, create: bool = True) -> Path:
    rel = contract.get("storage_paths", {}).get(key)
    if not rel:
        raise KeyError(f"Missing storage_paths['{key}'] in contract.yaml")
    target = resolve_repo_path(rel)
    if create:
        if target.suffix:
            target.parent.mkdir(parents=True, exist_ok=True)
        else:
            target.mkdir(parents=True, exist_ok=True)
    return target


def build_city_alias_map(contract: dict[str, Any]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for city_std, info in contract.get("city_registry", {}).items():
        mapping[city_std.lower()] = city_std
        code = str(info.get("code", "")).strip().lower()
        if code:
            mapping[code] = city_std
        for alias in info.get("aliases", []):
            mapping[str(alias).strip().lower()] = city_std
    return mapping


def resolve_city_std(raw_value: Any, contract: dict[str, Any], *, fallback_filename: str = "") -> str | None:
    alias_map = build_city_alias_map(contract)
    if raw_value is not None:
        cleaned = str(raw_value).strip().lower()
        if cleaned in alias_map:
            return alias_map[cleaned]
    if fallback_filename:
        stem = Path(fallback_filename).stem.lower()
        for token in stem.replace("-", "_").split("_"):
            if token in alias_map:
                return alias_map[token]
    return None
