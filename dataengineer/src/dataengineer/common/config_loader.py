# Mục đích: Đọc cấu hình YAML, giải quyết đường dẫn thư mục và chuẩn hóa tên 5 thành phố (city_std).

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

# Gốc thư mục dự án (chứa thư mục dataengineer/)
PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CONTRACT_PATH = PROJECT_ROOT / "dataengineer" / "configs" / "contract.yaml"


def resolve_repo_path(path_like: str | Path) -> Path:
    # Chuyển đường dẫn tương đối trong file YAML thành đường dẫn tuyệt đối chuẩn
    p = Path(path_like)
    return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()


def load_yaml(path_like: str | Path) -> dict[str, Any]:
    # Đọc file cấu hình YAML với bảng mã UTF-8
    target = resolve_repo_path(path_like)
    if not target.exists():
        raise FileNotFoundError(f"Không tìm thấy file cấu hình: {target}")
    with target.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_contract(contract_path: str | Path | None = None) -> dict[str, Any]:
    # Đọc hợp đồng dữ liệu tổng (contract.yaml)
    return load_yaml(contract_path or DEFAULT_CONTRACT_PATH)


def get_storage_path(contract: dict[str, Any], key: str, *, create: bool = True) -> Path:
    # Lấy đường dẫn lưu trữ theo khóa trong contract.yaml và tự tạo thư mục nếu chưa có
    rel = contract.get("storage_paths", {}).get(key)
    if not rel:
        raise KeyError(f"Thiếu cấu hình storage_paths['{key}'] trong contract.yaml")
    target = resolve_repo_path(rel)
    if create:
        (target.parent if target.suffix else target).mkdir(parents=True, exist_ok=True)
    return target


def build_city_alias_map(contract: dict[str, Any]) -> dict[str, str]:
    # Tạo bảng tra cứu từ tên tiếng Trung / mã viết tắt (cq, hz, sh, yt, jl) sang tên chuẩn city_std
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
    # Chuẩn hóa tên thành phố từ giá trị cột hoặc suy ra từ tên file nguồn (ví dụ delivery_jl.csv -> Jilin)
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
