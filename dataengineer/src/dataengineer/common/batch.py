# Mục đích: Sinh mã batch_id chuẩn `<source>_<tag>_<YYYYMMDD>_<HHMMSS>` và chốt danh mục trạng thái batch.

from __future__ import annotations

from datetime import datetime, timezone
import re

# 6 trạng thái vòng đời chuẩn của một batch từ lúc tiếp nhận đến khi nạp vào Data Warehouse
VALID_BATCH_STATUSES = (
    "stored",       # Đã lưu file gốc và metadata vào Raw Storage
    "cleaned",      # Đã hoàn tất làm sạch và đối soát số dòng (Task 4)
    "transformed",  # Đã biến đổi sang schema đích (Task 5)
    "validated",    # Đã vượt qua kiểm định chất lượng (Task 6)
    "loaded",       # Đã nạp thành công vào Data Warehouse (Task 7)
    "failed",       # Gặp lỗi nghiêm trọng, dừng xử lý batch này
)

# Bộ đếm phụ trong bộ nhớ để tránh trùng tên nếu 2 batch của cùng nguồn chạy trong cùng 1 giây
_SEEN_IDS: dict[str, int] = {}


def _clean_token(value: str) -> str:
    # Chuẩn hóa tên nguồn/nhãn về chữ thường, chỉ giữ chữ cái, số và dấu gạch dưới
    return re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower()).strip("_")


def generate_batch_id(source_name: str, tag: str | None = None) -> str:
    # Tạo mã batch dễ đọc theo chuẩn `<nguồn>_[nhãn]_<YYYYMMDD>_<HHMMSS>`
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    src = _clean_token(source_name)
    base_id = f"{src}_{_clean_token(tag)}_{ts}" if tag else f"{src}_{ts}"

    # Chỉ gắn thêm số thứ tự _02, _03 nếu phát sinh nhiều batch trùng đúng cùng 1 giây
    count = _SEEN_IDS.get(base_id, 0) + 1
    _SEEN_IDS[base_id] = count
    return base_id if count == 1 else f"{base_id}_{count:02d}"
