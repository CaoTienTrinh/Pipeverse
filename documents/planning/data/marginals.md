# Thống kê Phân phối Biên theo `city_std` (Stage D1)

* **Điều kiện kích hoạt:** Chỉ thực hiện sau khi Gate C đóng băng lược đồ (`contract.md`) và hoàn tất kiểm thử cách ly (`quality-report.md`).
* **Phạm vi:** 100% cột của 6 bảng sau làm sạch ở Stage C (hỗ trợ chạy đọc-chỉ theo lô hoặc lát cắt `--sample` trên CPU/RAM giới hạn).
* **Phạm vi cấm:** Tuyệt đối không chạy *cross-feature exploration* ngoài các câu hỏi của `A4`.

## 1. Chỉ số Thống kê Đơn biến Bắt buộc

* **Định danh & Phân loại:** Số bản ghi hợp lệ (`count`), tỷ lệ khuyết thiếu (`null %`), lực lượng giá trị duy nhất (`cardinality`).
* **Biến số & Thời lượng:** Số bản ghi hợp lệ (`count`), tỷ lệ khuyết thiếu (`null %`), giá trị cực trị (`min`, `max`), và các mốc phân vị (`P25`, `P50`, `P75`, `P90`).

## 2. Phân tầng Bắt buộc theo `city_std`

Bắt buộc tách riêng thống kê cho từng thành phố (`Chongqing`, `Hangzhou`, `Shanghai`, `Yantai`, `Jilin`) do chênh lệch sản lượng gần 60 lần (ví dụ `Jilin` `31,415` dòng giao so với `Hangzhou` `1,861,600`), tránh việc các đô thị lớn che lấp phân phối của địa bàn chuẩn `Chongqing` (`931,351` đơn giao). Tệp chi tiết số liệu được lưu đồng bộ tại `documents/planning/data/marginals.csv` (hoặc `.md`).