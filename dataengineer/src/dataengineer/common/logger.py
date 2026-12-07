# Mục đích: Thiết lập ghi log đồng thời ra màn hình console và file `data/logs/pipeline.log`.

from __future__ import annotations

import logging
from pathlib import Path

from .config_loader import PROJECT_ROOT


def get_logger(name: str = "dataengineer", log_dir: Path | None = None) -> logging.Logger:
    # Khởi tạo logger chuẩn UTF-8 (tránh nhân bản handler khi gọi nhiều lần)
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Luồng 1: In ra màn hình để dễ theo dõi khi chạy CLI / Notebook
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)
    logger.addHandler(stream_handler)

    # Luồng 2: Lưu lịch sử chạy vào file log cục bộ
    target_dir = log_dir or (PROJECT_ROOT / "dataengineer" / "data" / "logs")
    target_dir.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(target_dir / "pipeline.log", encoding="utf-8")
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    logger.propagate = False
    return logger
