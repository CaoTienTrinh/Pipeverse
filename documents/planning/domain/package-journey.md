# Cấu trúc Bản ghi, Vòng đời Sự kiện, Thứ tự Thời gian & Kiến trúc Lưu trữ (Stage A2)

* **Phiên bản:** v2.1 (Content-Audited — XES Lifecycle, 3-Tier Tie-Breaking & 3-Table Architecture)
* **Cơ sở lý thuyết:** *Process Mining Handbook* (Chương 1, 2, 6, 7, 8, 9, 12, 14; Best Practices `BP5–BP12`) đối chiếu với `Tài liệu nguồn dự án (README.md & architecture-spec.md)`.
* **Nguyên tắc Gate A:** Không quy chụp luồng quy trình vận hành hay trình tự di chuyển ngoài dữ liệu; mọi biến đổi phải bảo toàn tính nhân quả thời gian, tính bất biến của dữ liệu gốc và ranh giới giữa các nhánh.

---

## 1. Kiến trúc Tổng thể Hai Luồng Độc lập (`BP8`, `BP11`)

LaDe tách biệt thành hai luồng độc lập:

1. **Luồng A — Flattened Event Logs (Vĩ mô, nhánh CSV):** Dựng hai bảng Event Log tách riêng cho `Delivery` (`delivery_all`) và `Pickup` (`pickup_all`), liên kết không gian với `roads.csv` (`EPSG:3857`).
2. **Luồng B — Sensor Event Abstraction & Event Knowledge Graph (Vi mô, nhánh Pickle):** Triển khai thí điểm trên **Trùng Khánh (`Chongqing`)** (`delivery_traj_pkl` + `traj_20s`), trừu tượng hóa chuỗi ping 20s bằng đặc trưng không gian–thời gian nội tại và mô hình hóa đa thực thể bằng **Event Knowledge Graph (EKG)**.

---

## 2. Bốn Nhóm Cấu trúc Dữ liệu Quan sát

* **Đơn giao hàng (`delivery_all`, `delivery_traj_pkl`):** `1 dòng = 1 đơn hàng giao (order_id)` ở trạng thái hậu kiểm; không gộp chung với bảng lấy hàng thành vòng đời gói hàng khép kín.
* **Đơn lấy hàng (`pickup_all`, `pickup_traj_pkl`):** `1 dòng = 1 đơn hàng thu gom (order_id)` ở trạng thái hậu kiểm, kèm cột khung giờ hẹn.
* **Quan sát vị trí đa đối tượng (`traj_20s`):** Dữ liệu quan sát bảng không cân bằng theo `(postman_id, ds)` và `gps_time`, không có `order_id`; việc tái tạo quỹ đạo cục bộ chỉ thực hiện sau khi phân mảnh theo `(postman_id, ds)` và kiểm tra khoảng cách lấy mẫu $\Delta t$.
* **Tham chiếu không gian tĩnh (`roads.csv`):** `1 dòng = 1 đoạn đường OpenStreetMap (osm_id)` gồm hình học `LINESTRING` (`EPSG:3857`) và thuộc tính hạ tầng tĩnh.

---

## 3. Trích xuất Vòng đời XES, Phân loại Timestamp & Quy tắc Sắp xếp 3 Bậc (Luồng A)

### 3.1. Xoay bảng (Unpivot) theo chuẩn XES Transactional Lifecycle
* **Log Delivery (`delivery_all`):** Unpivot `(accept_time, delivery_time)` thành `Activity = "Delivery"` với `Lifecycle ∈ {start, complete}`.
* **Log Pickup (`pickup_all`):** Unpivot `(accept_time, pickup_time)` thành `Activity = "Pickup"` với `Lifecycle ∈ {start, complete}` *(không dùng `got_gps_time` để đảm bảo Completeness)*.
* **Phân tách thời gian:** $\text{Service Time} = \#\text{time}(e_{\text{complete}}) - \#\text{time}(e_{\text{start}})$ trên cùng `order_id`; $\text{Waiting Time}$ đo khi nhóm theo `(courier_id, ds)`.

### 3.2. Phân loại Immutable vs. Mutable Timestamps

| Nhóm cột thời gian | Nguyên mẫu (Archetype) | Quy tắc sử dụng |
| :--- | :--- | :--- |
| `accept_time`, `delivery_time`, `pickup_time` | `Timestamp – immutable` | Trục thời gian chính để unpivot `start` / `complete` và dựng *control-flow*. |
| `accept_gps_time`, `delivery_gps_time`, `pickup_gps_time` | `Timestamp – immutable` *(tại thời điểm ghi nhận)* | Khóa phụ bậc 1 khi trùng phút; phải qua kiểm tra hợp lý. |
| `time_window_start`, `time_window_end` *(và mốc tham chiếu)* | `Timestamp – mutable` / thuộc tính tham chiếu | Cấm đưa vào làm sự kiện điều phối luồng chính; chỉ lưu ở `Case / Order Table` để đối chiếu SLA. |

### 3.3. Quy tắc Sắp xếp 3 Bậc (Tie-Breaking Hierarchy) cho Mốc Thời gian Làm tròn Phút (`:00`)
Khi sắp xếp các sự kiện trong cùng một `order_id`, áp dụng thứ tự 3 bậc:
1. **Khóa chính:** Mốc thời gian chuẩn hóa (`accept_time`, `delivery_time` / `pickup_time`).
2. **Khóa phụ bậc 1:** Nếu trùng phút (`:00`), dùng `*_gps_time` tương ứng nếu không khuyết, không đảo thứ tự ngày/giờ và nằm trong ngưỡng độ lệch cấu hình (`configurable & unverified — pending Gate C/D`).
3. **Khóa phụ bậc 2:** Trường thứ tự cưỡng bức `sort_rank` (`start = 1`, `complete = 2`), kèm cờ `is_same_minute_tiebroken`.

---

## 4. Kiến trúc Lưu trữ Chuẩn Hóa & Phân loại 87 Cột Gốc

* **Kiến trúc lưu trữ (`data/processed/`):** Áp dụng thống nhất kiến trúc **3 bảng liên kết** (`Event Table`, `Case / Order Table`, `Spatial Contextual Table`) cho Luồng A và các bảng thành phần `EKG` (`Nodes_Event`, `Nodes_Entity`, `Edges_Corr`, `Edges_DF`) cho Luồng B *(tiền tố `u1_*` / `u2_*` nếu dùng làm tên tệp vật lý được hiểu là quy ước đặt tên tệp dự kiến, không tạo cấu trúc dữ liệu song song đối lập)*.
* **Nhãn hoạt động:** Luồng A dùng `(activity, lifecycle)` (`Delivery` / `Pickup` với `start` / `complete`); Luồng B dùng `(e.act, e.time)` với tập nhãn đóng `Receipt`, `Dwell_Wait`, `Arrive_Customer_POI`, `Sign_Complete`.
* **Phân loại đủ 87 cột của 6 bảng** vào 5 nhóm thuộc tính Event Log: Case/Entity IDs, Activity & Lifecycle, Timestamp, Resource, và Event/Spatial Context.