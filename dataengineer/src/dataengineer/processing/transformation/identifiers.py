# Mục đích: Tạo mã định danh cố định bằng băm SHA-256 giúp chạy lại nhiều lần luôn ra đúng cùng một mã.

from __future__ import annotations

import hashlib
from typing import Any


def make_deterministic_id(prefix: str, *parts: Any, length: int = 16) -> str:
    joined = "|".join("" if p is None else str(p).strip() for p in parts)
    digest = hashlib.sha256(joined.encode("utf-8")).hexdigest()[:length]
    return f"{prefix}_{digest}"
