"""Base Collector contract enabling plug-and-play multi-source ingestion (AC-13)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class RawBatchResult:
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
    """Common interface for Pipeline 1 (Static Dataset) and Pipeline 2 (External Sources)."""

    def __init__(self, source_config: dict[str, Any], contract: dict[str, Any]) -> None:
        self.source_config = source_config
        self.contract = contract
        self.source_name = str(source_config.get("source_name", "unknown"))
        self.pipeline_id = str(source_config.get("pipeline_id", "pipeline_2"))
        self.source_type = str(source_config.get("source_type", "external"))

    @abstractmethod
    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        """Execute source collection and persist immutable raw batches."""
