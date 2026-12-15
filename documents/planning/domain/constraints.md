# Nhật ký Ràng buộc Cấu trúc Event Log & 7 Điều kiện Tiên quyết (Stage A5)

* **Phiên bản:** v2.2 (Honest Data Audit & Unverified Threshold Flags)
* **Mục đích:** Khóa ranh giới dữ liệu nhằm chống *data leakage*, *false joins*, *CRS mismatch*, *selection bias*, *Convergence/Divergence* và kiểm nghiệm các điều kiện tiên quyết trước khi chạy Process Discovery.

## 1. Nhật ký Ràng buộc & Giới hạn Kỹ thuật (`C1–C9`)

| Mã | Ràng buộc / Giới hạn | Bằng chứng & Cơ chế | Quy tắc bắt buộc | Trạng thái |
| :--- | :--- | :--- | :--- | :--- |
| **C1** | Khung giờ hẹn chỉ có ở chiều lấy hàng | `pickup_all` và `pickup_traj_pkl` có cột khung giờ hẹn; `delivery_all` và `delivery_traj_pkl` không có. | Không tạo chỉ số trễ khung giờ hẹn cho luồng giao hàng. | `verified: yes` |
| **C2** | Trùng giả `order_id` giữa giao và lấy | `order_id` tự tăng độc lập theo từng bảng (`4,488,810 / 4,514,661` = `99.43%` mã trùng giả). Ngược lại, trùng `4,874 / 4,877` shipper (`99.94%`) nội bộ CSV. | **Cấm join** `delivery_all` với `pickup_all` trên `order_id`; chỉ gộp theo `(courier_id, ds)` hoặc `(aoi_id, ds)`. | `verified: by prior EDA` |
| **C3** | Cô lập nhánh CSV và nhánh Pickle | `0.00%` giao nhau giữa nhánh CSV (`184` ngày, `ds` `501–1031`, ID số nguyên) và nhánh Pickle (`31` ngày, `ds` `321–420`, ID MD5 32 ký tự). | **Cấm nối chéo** ID hoặc trục `ds` giữa hai nhánh. | `verified: by prior EDA` |
| **C4** | Độ phủ giao thoa không toàn phần (`Selection Bias`) | Khớp `(delivery_user_id, ds) == (postman_id, ds)` với `traj_20s` đạt `26.93%` (`251,625 / 934,299`; `860 / 2,079` shipper = `41.37%`) ở chiều giao và `18.73%` (`210,423 / 1,123,309`; `1,136 / 10,484` shipper = `10.84%`) ở chiều lấy. | Ghi nhận thiên lệch chọn mẫu; không mặc định suy rộng kết quả `traj_20s` cho toàn bộ dân số. | `verified: yes` |
| **C5** | Quan hệ nhiều–nhiều với tập đơn mở $O_{\text{active}}(t)$ | `traj_20s` không có `order_id`; shipper xử lý đồng thời nhiều đơn. | Ánh xạ tới tập đơn đang mở $O_{\text{active}}(t) = \{o \mid t_{\text{accept}}(o) \le t \le t_{\text{complete}}(o)\}$; không gán cứng 1 ping di chuyển cho 1 đơn lẻ. | `verified: yes` |
| **C6** | Ba hệ quy chiếu tọa độ tách biệt | Nhánh CSV (`WGS84 -> EPSG:3857`), `roads.csv` (`EPSG:3857`), và nhánh Pickle (hệ mét phẳng ẩn danh). | **Cấm chồng lớp** nhánh Pickle lên `roads.csv` hoặc quy đổi chéo sang tọa độ `*_all`. | `verified: yes` |
| **C7** | Khuyết phân hóa & `roads["maxspeed"]` | `roads.csv` khuyết `524,280 / 531,280` dòng `maxspeed` (`98.68%` / `~98.7%`, mã hóa `'0'` hoặc `NaN`); một số cột GPS khuyết có cấu trúc. | Chuẩn hóa đồng nhất cả `'0'` lẫn `NaN` trước khi loại bỏ `maxspeed`; giữ cột `nullable by design` làm đặc trưng, không xóa dòng ngầm. | `verified: yes` |
| **C8** | Làm sạch định dạng kỹ thuật | Lọc nhiễu tọa độ trên `traj_20s` bằng điều kiện `(lat > 1000.0) & (lng > 1000.0)` (đối chiếu 2 mốc `51,122,253` vs. `50,874,443` từ `51,122,257` dòng gốc — chờ xác minh log); ghép năm `"2022-"` cho chuỗi thời gian `MM-DD HH:MM:SS`; đọc `roads.csv` bằng `line.split(sep, 11)`. | Áp dụng đúng quy tắc đọc/lọc từng bảng ở Stage C; đối chiếu lại log lọc của `traj_20s`. | `verified: yes (rules)` / `pending log check (traj_20s count)` |
| **C9** | Hiện tượng vận hành & chênh lệch quy mô đô thị | `11.77%` đơn giao tại `Chongqing` vượt `R_prior` (trung vị lệch `815–1,011 m`); `Jilin` (`31,415` dòng giao) nhỏ hơn `Hangzhou` (`1,861,600`) gần 60 lần (`59.26x`). | Tách riêng các ca lệch ngày/vượt chuẩn; phân tầng theo `city_std`, lấy `Chongqing` làm địa bàn chuẩn. | `verified: yes (Chongqing offset, city scale)` / `pending Gate C (gps_lag, rollover)` |

## 2. Bảy Điều kiện Tiên quyết (Invariants) Trước Process Discovery

1. **Mandatory Attribute Completeness:** 100% sự kiện Luồng A có đủ `order_id`, `activity`, `timestamp`; 100% nút `:Event` Luồng B có đủ `act`, `time` và gắn ít nhất 1 cạnh `:corr` tới `:Entity`.
2. **Strict Partial Order & Time Consistency:** Thứ tự $\prec$ nhất quán với trục thời gian, không đảo ngược nhân quả.
3. **Zero Unresolved Same-Timestamp Collisions:** Mọi cặp sự kiện liên tiếp trên cùng một ca hoặc `df-path` thực thể đều có thứ tự xác định qua mốc thời gian hoặc khóa phụ `sort_rank` / `event_id`.
4. **Non-Negative Lifecycle Duration:** Mọi cặp `start`–`complete` và cụm dừng hợp lệ đều thỏa mãn $\Delta t \ge 0$.
5. **Event Count Invariance:** Số nút `:Event` trên `EKG` khớp 1–1 với số bản ghi sự kiện hợp lệ sau trừu tượng hóa ($|N^{\text{Event}}| = |E|$).
6. **Entity-Consistent `df-path` Integrity:** Mọi cạnh `:df` có `df.ent = n` nối đúng hai nút `:Event` cùng có cạnh `:corr` tới thực thể `n`.
7. **Controlled Activity Vocabulary & Unit Harmonization:** Thống nhất đơn vị (`m`, `s`), múi giờ `CST (UTC+8)` và tập nhãn hoạt động đóng, không ghép ID/ngưỡng/vận tốc vào tên nhãn.