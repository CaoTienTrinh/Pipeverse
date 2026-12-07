# Mục đích: Gói xử lý dữ liệu thống nhất (Làm sạch -> Biến đổi -> Kiểm định -> Điều phối toàn luồng).

from __future__ import annotations

from typing import Any


def __getattr__(name: str) -> Any:
    # Nạp lười (lazy import) để tránh vòng lặp phụ thuộc giữa `processing` và `warehouse`
    if name == "MultiSourcePipelineRunner":
        from .runner import MultiSourcePipelineRunner

        return MultiSourcePipelineRunner
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = ["MultiSourcePipelineRunner"]
