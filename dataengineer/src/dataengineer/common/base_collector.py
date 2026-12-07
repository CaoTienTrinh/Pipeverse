# Mục đích: Định nghĩa khung giao tiếp chuẩn (BaseCollector) giúp thêm nguồn dữ liệu mới không cần sửa code cũ (AC-13).

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class RawBatchResult:
    # Kết quả chuẩn trả về sau khi một bộ thu thập lưu xong dữ liệu vào Raw Storage
    batch_id: str
    pipeline_id: str
    source_name: str
    dataset_group: str
    status: str
    record_count: int
    batch_dir: Path
    original_file: Path | None
    extracted_parquet: Path | None
    checksum_sha256: str
    metadata_path: Path
    error_message: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class BaseCollector(ABC):
    # Lớp cơ sở chung cho cả Pipeline 1 (LaDe có sẵn) và Pipeline 2 (API / Web / File ngoài)

    def __init__(self, source_config: dict[str, Any], contract: dict[str, Any]) -> None:
        self.source_config = source_config
        self.contract = contract
        self.source_name = str(source_config.get("source_name", "unknown"))
        self.pipeline_id = str(source_config.get("pipeline_id", "pipeline_2"))
        self.source_type = str(source_config.get("source_type", "external"))

    @abstractmethod
    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        # Thu thập dữ liệu từ nguồn và ghi thành các Raw Batch bất biến
        raise NotImplementedError
