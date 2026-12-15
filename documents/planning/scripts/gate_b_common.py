from __future__ import annotations

import gc
import hashlib
import json
from pathlib import Path
from typing import Dict, Iterator, List, Optional

import pandas as pd

DEFAULT_DATA_DIR = Path(r"D:\lade-ai-engine\data")
DEFAULT_MANIFEST_DIR = DEFAULT_DATA_DIR / "manifest"
DEFAULT_EVIDENCE_DIR = Path(r"D:\lade-ai-engine\documents\planning\data\evidence")

# Ánh xạ chuẩn hóa 5 thành phố (K5)
CITY_MAP: Dict[str, str] = {
    "重庆市": "Chongqing",
    "cq": "Chongqing",
    "Chongqing": "Chongqing",
    "杭州市": "Hangzhou",
    "hz": "Hangzhou",
    "Hangzhou": "Hangzhou",
    "上海市": "Shanghai",
    "sh": "Shanghai",
    "Shanghai": "Shanghai",
    "烟台市": "Yantai",
    "yt": "Yantai",
    "Yantai": "Yantai",
    "吉林市": "Jilin",
    "jl": "Jilin",
    "Jilin": "Jilin",
}

# Danh mục 17 tệp vật lý trong kho Cainiao-AI/LaDe
EXPECTED_FILES: List[Dict[str, str]] = [
    {"rel_path": "delivery/delivery_cq.csv", "group": "delivery_all", "role": "core", "city_hint": "Chongqing"},
    {"rel_path": "delivery/delivery_hz.csv", "group": "delivery_all", "role": "core", "city_hint": "Hangzhou"},
    {"rel_path": "delivery/delivery_sh.csv", "group": "delivery_all", "role": "core", "city_hint": "Shanghai"},
    {"rel_path": "delivery/delivery_yt.csv", "group": "delivery_all", "role": "core", "city_hint": "Yantai"},
    {"rel_path": "delivery/delivery_jl.csv", "group": "delivery_all", "role": "core", "city_hint": "Jilin"},
    {"rel_path": "pickup/pickup_cq.csv", "group": "pickup_all", "role": "core", "city_hint": "Chongqing"},
    {"rel_path": "pickup/pickup_hz.csv", "group": "pickup_all", "role": "core", "city_hint": "Hangzhou"},
    {"rel_path": "pickup/pickup_sh.csv", "group": "pickup_all", "role": "core", "city_hint": "Shanghai"},
    {"rel_path": "pickup/pickup_yt.csv", "group": "pickup_all", "role": "core", "city_hint": "Yantai"},
    {"rel_path": "pickup/pickup_jl.csv", "group": "pickup_all", "role": "core", "city_hint": "Jilin"},
    {"rel_path": "data_with_trajectory_20s/delivery_five_cities.pkl.xz", "group": "delivery_traj_pkl", "role": "core", "city_hint": "multi"},
    {"rel_path": "data_with_trajectory_20s/pickup_five_cities.pkl.xz", "group": "pickup_traj_pkl", "role": "core", "city_hint": "multi"},
    {"rel_path": "data_with_trajectory_20s/courier_detailed_trajectory_20s.pkl.xz", "group": "traj_20s", "role": "core", "city_hint": "multi"},
    {"rel_path": "road-network/roads.csv", "group": "roads", "role": "core", "city_hint": "multi"},
    {"rel_path": "delivery_five_cities.csv", "group": "preview_root", "role": "excluded_sample", "city_hint": "multi"},
    {"rel_path": "pickup_five_cities.csv", "group": "preview_root", "role": "excluded_sample", "city_hint": "multi"},
    {"rel_path": "courier_detailed_trajectory.zip", "group": "preview_root", "role": "excluded_sample", "city_hint": "multi"},
]

ROADS_COLS: List[str] = [
    "osm_id", "code", "fclass", "name", "ref", "oneway",
    "maxspeed", "layer", "bridge", "tunnel", "city", "geometry",
]


def normalize_city(series: pd.Series) -> pd.Series:
    """Chuẩn hóa tên thành phố Anh/Trung về 5 nhãn chuẩn city_std."""
    s = series.astype(str).str.strip()
    mapped = s.map(CITY_MAP)
    return mapped.fillna("UNMAPPED:" + s)


def compute_sha256_streaming(file_path: Path, block_size: int = 1024 * 1024) -> str:
    """Tính mã băm SHA256 theo từng khối 1 MB để không tốn RAM."""
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(block_size), b""):
            h.update(chunk)
    return h.hexdigest()


def iter_csv_chunks(
    file_path: Path,
    usecols: Optional[List[str]] = None,
    chunksize: int = 250_000,
    sample_rows: Optional[int] = None,
) -> Iterator[pd.DataFrame]:
    """Đọc CSV theo chunk với tùy chọn giới hạn số dòng mẫu."""
    rows_yielded = 0
    reader = pd.read_csv(
        file_path,
        usecols=usecols,
        chunksize=chunksize,
        low_memory=False,
    )
    for chunk in reader:
        if sample_rows is not None:
            remaining = sample_rows - rows_yielded
            if remaining <= 0:
                break
            if len(chunk) > remaining:
                chunk = chunk.iloc[:remaining]
        rows_yielded += len(chunk)
        yield chunk
        if sample_rows is not None and rows_yielded >= sample_rows:
            break


def iter_roads_chunks(
    file_path: Path,
    usecols: Optional[List[str]] = None,
    chunksize: int = 100_000,
    sample_rows: Optional[int] = None,
) -> Iterator[pd.DataFrame]:
    """Đọc roads.csv an toàn bằng split(sep, n_split), strip() khoảng trắng và quy đổi ô trống về None."""
    target_cols = usecols if usecols is not None else ROADS_COLS
    rows_buffer: List[List[Optional[str]]] = []
    rows_yielded = 0

    with file_path.open("r", encoding="utf-8", errors="replace") as f:
        header_line = f.readline().strip()
        if not header_line:
            return
        sep = "\t" if "\t" in header_line else ","
        header_cols = [c.strip() for c in header_line.split(sep)]
        n_split = len(header_cols) - 1
        col_indices = [header_cols.index(c) for c in target_cols]

        for line in f:
            if not line.strip():
                continue
            if sample_rows is not None and rows_yielded >= sample_rows:
                break
            parts = line.rstrip("\r\n").split(sep, n_split)
            if len(parts) < len(header_cols):
                parts.extend([""] * (len(header_cols) - len(parts)))
            row: List[Optional[str]] = []
            for i in col_indices:
                val = parts[i].strip()
                row.append(None if val in ("", "nan", "NaN", "None", "NULL") else val)
            rows_buffer.append(row)
            rows_yielded += 1
            if len(rows_buffer) >= chunksize:
                yield pd.DataFrame(rows_buffer, columns=target_cols)
                rows_buffer.clear()

    if rows_buffer:
        yield pd.DataFrame(rows_buffer, columns=target_cols)
        rows_buffer.clear()


def load_pickle_df(
    file_path: Path,
    usecols: Optional[List[str]] = None,
    sample_rows: Optional[int] = None,
) -> pd.DataFrame:
    """Nạp tệp .pkl.xz với lọc cột/dòng sớm và thu hồi RAM ngay lập tức."""
    df = pd.read_pickle(file_path, compression="xz")
    if sample_rows is not None and len(df) > sample_rows:
        df = df.iloc[:sample_rows]
    if usecols is not None:
        df = df[usecols].copy()
    gc.collect()
    return df


def save_json(data: dict, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)