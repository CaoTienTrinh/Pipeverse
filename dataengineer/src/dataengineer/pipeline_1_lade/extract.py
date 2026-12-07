# Mục đích: Task 1.3, 1.5, 1.6 — Đọc dữ liệu LaDe theo lô giới hạn RAM và lưu thành Raw Batch bất biến.

from __future__ import annotations

from typing import Any

import pandas as pd

from dataengineer.common.base_collector import BaseCollector, RawBatchResult
from dataengineer.common.batch import generate_batch_id
from dataengineer.common.logger import get_logger
from dataengineer.pipeline_1_lade.identify import DiscoveredLaDeFile, identify_lade_files
from dataengineer.pipeline_1_lade.inspect_files import detect_delimiter, inspect_single_file
from dataengineer.raw_storage.writer import RawStorageWriter


class LaDeBatchExtractor(BaseCollector):
    # Bộ trích xuất dữ liệu LaDe (Pipeline 1) không cần crawler, đọc trực tiếp từ file cục bộ

    def __init__(self, source_config: dict[str, Any], contract: dict[str, Any]) -> None:
        super().__init__(source_config, contract)
        self.logger = get_logger("pipeline_1.extract")
        self.writer = RawStorageWriter(contract)

    def _read_bounded_dataframe(self, item: DiscoveredLaDeFile, *, sample: bool) -> pd.DataFrame:
        # Giới hạn số dòng ở chế độ sample hoặc đọc theo từng chunk để bảo vệ RAM máy cá nhân
        max_rows = int(self.contract.get("execution_governance", {}).get("sample_max_rows_per_file", 5000))
        chunk_size = int(self.contract.get("execution_governance", {}).get("chunk_size", 50000))
        path = item.path

        if path.name.endswith(".parquet"):
            df = pd.read_parquet(path)
            return df.head(max_rows) if sample else df

        if path.name.endswith(".pkl.xz"):
            df = pd.read_pickle(path)
            return df.head(max_rows) if sample else df

        delim = detect_delimiter(path)
        if sample:
            return pd.read_csv(path, sep=delim, nrows=max_rows, dtype=str, low_memory=False)

        chunks = [
            chunk
            for chunk in pd.read_csv(path, sep=delim, chunksize=chunk_size, dtype=str, low_memory=False)
        ]
        return pd.concat(chunks, ignore_index=True) if chunks else pd.DataFrame()

    def collect(
        self,
        *,
        sample: bool = True,
        cities_filter: set[str] | None = None,
    ) -> list[RawBatchResult]:
        discovered = identify_lade_files(self.contract, sample=sample)
        results: list[RawBatchResult] = []

        for item in discovered:
            if cities_filter and item.city_std != "ALL" and item.city_std not in cities_filter:
                continue

            tag = f"{item.dataset_type}_{item.city_std.lower()}"
            batch_id = generate_batch_id("lade", tag=tag)

            try:
                # Bước 1: Kiểm tra cấu trúc cột trước khi đọc; nếu sai schema thì đánh dấu batch 'failed'
                inspection = inspect_single_file(item)
                if not inspection["schema_valid"]:
                    msg = f"Thiếu cột bắt buộc trong {item.path.name}: {inspection['missing_columns']}"
                    self.logger.error(msg)
                    results.append(
                        self.writer.write_failed_batch(
                            batch_id=batch_id,
                            pipeline_id="pipeline_1",
                            source_name="lade",
                            source_type="static_dataset",
                            dataset_group=item.dataset_type,
                            error_message=msg,
                        )
                    )
                    continue

                # Bước 2: Đọc dữ liệu và lưu bản gốc + metadata vào Raw Storage
                df = self._read_bounded_dataframe(item, sample=sample)
                res = self.writer.write_dataframe_batch(
                    batch_id=batch_id,
                    pipeline_id="pipeline_1",
                    source_name="lade",
                    source_type="static_dataset",
                    dataset_group=item.dataset_type,
                    df=df,
                    source_file_path=None if sample else item.path,
                    original_filename=item.path.name,
                    extra_meta={
                        "city_std": item.city_std,
                        "dataset_type": item.dataset_type,
                        "sample_mode": sample,
                        "source_sha256": inspection["sha256"],
                    },
                )
                self.logger.info(
                    "Đã lưu Raw Batch LaDe %s (%s/%s): %d dòng",
                    res.batch_id,
                    item.dataset_type,
                    item.city_std,
                    res.record_count,
                )
                results.append(res)
            except Exception as exc:
                self.logger.exception("Lỗi khi đọc file LaDe %s", item.path)
                results.append(
                    self.writer.write_failed_batch(
                        batch_id=batch_id,
                        pipeline_id="pipeline_1",
                        source_name="lade",
                        source_type="static_dataset",
                        dataset_group=item.dataset_type,
                        error_message=str(exc),
                    )
                )

        return results
