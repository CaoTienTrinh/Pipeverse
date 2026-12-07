# Mục đích: Nhập các file dataset bên ngoài (CSV, TSV, JSON, Parquet) vào Raw Storage của Pipeline 2.

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from dataengineer.common.base_collector import BaseCollector, RawBatchResult
from dataengineer.common.batch import generate_batch_id
from dataengineer.pipeline_2_external.parsers import parse_csv_bytes, parse_json_bytes, parse_parquet_bytes
from dataengineer.raw_storage.writer import RawStorageWriter


class ExternalFileImporter(BaseCollector):
    # Bộ nhập file tĩnh bên ngoài, giữ nguyên file gốc trong original/ trước khi chuyển sang bảng

    def __init__(self, source_config: dict[str, Any], contract: dict[str, Any]) -> None:
        super().__init__(source_config, contract)
        self.writer = RawStorageWriter(contract)

    def import_file(self, file_path: str | Path, dataset_group: str = "external_file") -> RawBatchResult:
        path = Path(file_path)
        batch_id = generate_batch_id(self.source_name, tag=path.stem)
        raw_bytes = path.read_bytes()
        suffix = path.suffix.lower()

        # Tự chọn bộ đọc phù hợp với đuôi định dạng file
        if suffix == ".csv":
            df = parse_csv_bytes(raw_bytes)
        elif suffix == ".tsv":
            df = parse_csv_bytes(raw_bytes, delimiter="\t")
        elif suffix == ".json":
            parsed = parse_json_bytes(raw_bytes)
            rows = parsed if isinstance(parsed, list) else parsed.get("records", [parsed])
            df = pd.DataFrame(rows)
        elif suffix == ".parquet":
            df = parse_parquet_bytes(raw_bytes)
        else:
            raise ValueError(f"Chưa hỗ trợ định dạng file ngoài: {suffix}")

        return self.writer.write_dataframe_batch(
            batch_id=batch_id,
            pipeline_id="pipeline_2",
            source_name=self.source_name,
            source_type="dataset_import",
            dataset_group=dataset_group,
            df=df,
            raw_bytes=raw_bytes,
            original_filename=path.name,
        )

    def collect(self, *, sample: bool = True) -> list[RawBatchResult]:
        del sample
        return [self.import_file(p) for p in self.source_config.get("files", [])]
