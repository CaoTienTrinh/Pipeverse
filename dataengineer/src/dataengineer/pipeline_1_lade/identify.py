# Mục đích: Task 1.1 — Xác định các file LaDe hợp lệ cần nạp và loại bỏ 3 file trích mẫu dư thừa ở gốc.

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dataengineer.common.config_loader import get_storage_path, resolve_city_std, resolve_repo_path


@dataclass(frozen=True)
class DiscoveredLaDeFile:
    # Thông tin một file nguồn LaDe đã được phân loại nhóm và thành phố chuẩn
    dataset_type: str  # 'delivery' | 'pickup' | 'road_network' | 'trajectory'
    city_std: str      # Tên thành phố chuẩn (Chongqing, Hangzhou, Shanghai, Yantai, Jilin) hoặc 'ALL'
    path: Path
    is_sample_slice: bool


def _candidate_search_dirs(contract: dict[str, Any]) -> list[Path]:
    # Ưu tiên quét thư mục dataengineer/data/input/lade, sau đó tới data/raw nếu có
    dirs: list[Path] = []
    input_dir = get_storage_path(contract, "input_dir", create=True) / "lade"
    input_dir.mkdir(parents=True, exist_ok=True)
    dirs.append(input_dir)

    for rel in contract.get("storage_paths", {}).get("fallback_raw_dirs", []):
        p = resolve_repo_path(rel)
        if p.exists():
            dirs.append(p)
    return dirs


def identify_lade_files(
    contract: dict[str, Any],
    *,
    sample: bool = True,
    include_fixture_trajectory: bool = True,
) -> list[DiscoveredLaDeFile]:
    # Bước 1: Lấy danh sách 3 file trích mẫu ở thư mục gốc cần loại bỏ để tránh nhiễu phiên bản
    excluded = {
        name.lower()
        for name in contract.get("source_of_truth", {}).get("excluded_root_sample_files", [])
    }
    excluded.add("courier_detailed_trajectory.csv")

    selected: dict[tuple[str, str], DiscoveredLaDeFile] = {}

    # Bước 2: Quét các thư mục đầu vào và phân loại file vào đúng 4 nhóm LaDe
    for folder in _candidate_search_dirs(contract):
        for path in sorted(folder.rglob("*")):
            if not path.is_file():
                continue
            lname = path.name.lower()
            if lname in excluded:
                continue

            is_slice = "sample" in lname
            dataset_type: str | None = None
            city_std = "ALL"

            if lname.startswith("delivery_") and lname.endswith(".csv"):
                dataset_type = "delivery"
                city_std = resolve_city_std(None, contract, fallback_filename=path.name) or "UNKNOWN"
            elif lname.startswith("pickup_") and lname.endswith(".csv"):
                dataset_type = "pickup"
                city_std = resolve_city_std(None, contract, fallback_filename=path.name) or "UNKNOWN"
            elif lname.startswith("roads") and lname.endswith((".csv", ".tsv")):
                dataset_type = "road_network"
                city_std = "ALL"
            elif ("trajectory" in lname) and lname.endswith((".pkl.xz", ".parquet", ".csv")):
                dataset_type = "trajectory"
                city_std = "ALL"

            if dataset_type is None or city_std == "UNKNOWN":
                continue

            # Mỗi cặp (nhóm dữ liệu, thành phố) chỉ chọn 1 file phù hợp nhất với chế độ sample/full
            key = (dataset_type, city_std)
            candidate = DiscoveredLaDeFile(
                dataset_type=dataset_type,
                city_std=city_std,
                path=path,
                is_sample_slice=is_slice,
            )
            if key not in selected:
                selected[key] = candidate
            else:
                existing = selected[key]
                if (not sample and existing.is_sample_slice and not candidate.is_sample_slice) or (
                    sample and not existing.is_sample_slice and candidate.is_sample_slice
                ):
                    selected[key] = candidate

    # Bước 3: Dùng file mẫu trajectory nhỏ trong tests/fixtures khi chưa tải file .pkl.xz nặng 490MB
    if include_fixture_trajectory and ("trajectory", "ALL") not in selected:
        fixture_traj = resolve_repo_path("dataengineer/tests/fixtures/lade_trajectory_sample.csv")
        if fixture_traj.exists():
            selected[("trajectory", "ALL")] = DiscoveredLaDeFile(
                dataset_type="trajectory",
                city_std="ALL",
                path=fixture_traj,
                is_sample_slice=True,
            )

    return sorted(selected.values(), key=lambda x: (x.dataset_type, x.city_std))
