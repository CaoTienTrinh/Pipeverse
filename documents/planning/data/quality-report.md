# Báo cáo Kiểm thử Hợp đồng & Cách ly Lỗi (Stage C3)

* **Chế độ chạy kiểm thử:** `--config --sample` (lát cắt 1 ngày / thành phố chuẩn `Chongqing`).
* **Đầu ra:** Dữ liệu sạch xuất định dạng Apache Parquet tại `data/processed/`; bản ghi vi phạm ngưỡng tại `data/processed/quarantine/`.

## 1. Tổng hợp Thực thi Kiểm thử Mẫu (`--config --sample`)

* **Tình trạng thực thi:** `[Cần điền kết quả chạy thực tế sau khi thực thi script kiểm định Stage C trên lát cắt mẫu 1 ngày / Chongqing]`.
* **Quy tắc ghi nhận bắt buộc:**
  1. Báo cáo đủ tổng số bản ghi đầu vào, số bản ghi `PASS`, số bản ghi `FAIL` và tỷ lệ `%` vi phạm theo từng quy tắc kiểm định trong `requirements.md`.
  2. Liệt kê rõ các cột `nullable by design` được giữ nguyên giá trị khuyết thiếu (không tính là lỗi `FAIL`).
  3. Xác nhận 100% bản ghi `FAIL` đã được ghi vào `data/processed/quarantine/` kèm mã lý do vi phạm (`reject_reason`) và không xảy ra thao tác `dropna()` ngầm làm mất dòng không rõ nguyên nhân.
  4. Đánh giá mức độ sẵn sàng dữ liệu của từng bảng cho danh sách bài toán ứng viên mở (`A4`: `T1A–T4`) trước khi mở cổng Gate C.