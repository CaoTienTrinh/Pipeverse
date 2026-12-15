# Hợp đồng Lược đồ 6 Bảng Lõi & Kiến trúc Parquet (Stage C1)

* **Kiến trúc lưu trữ chuẩn hóa (`data/processed/`):** Áp dụng thống nhất kiến trúc **3 bảng liên kết** (`Event Table`, `Case / Order Table`, `Spatial Contextual Table`) cho Luồng A và các bảng thành phần `EKG` (`Nodes_Event`, `Nodes_Entity`, `Edges_Corr`, `Edges_DF`) cho Luồng B *(tiền tố `u1_*` / `u2_*` nếu dùng làm tên tệp vật lý là quy ước đặt tên dự kiến, không tạo cấu trúc song song đối lập)*.
* **Chuẩn hóa chung:** `ds` (`501–1031` trên CSV; `321–420` trên Pickle); chuỗi thời gian `MM-DD HH:MM:SS` ghép tiền tố `"2022-"` sang `datetime64` (`CST / UTC+8`); 3 hệ tọa độ tách biệt (`WGS84 -> EPSG:3857` trên `*_all`, `EPSG:3857` trên `roads.csv`, hệ mét phẳng ẩn danh trên nhánh Pickle).
* **Đặc tả 6 bảng (87 cột gốc):**
  1. **`delivery_all` (17 cột):** `order_id`, `region_id`, `city` ($\rightarrow$ `city_std`), `courier_id`, `lng`, `lat` ($\rightarrow$ `target_x_m`, `target_y_m`), `aoi_id`, `aoi_type`, `accept_time`, `accept_gps_time` (`nullable by design`), `accept_gps_lng`, `accept_gps_lat` (`nullable by design` $\rightarrow$ `accept_x_m`, `accept_y_m`), `delivery_time`, `delivery_gps_time`, `delivery_gps_lng`, `delivery_gps_lat` ($\rightarrow$ `end_x_m`, `end_y_m`), `ds`. Unpivot `(accept_time, delivery_time)` thành `Activity = "Delivery"` (`start` / `complete`). Cấm join `pickup_all` trên `order_id`.
  2. **`pickup_all` (19 cột):** Gồm các cột định danh/tọa độ/mốc nhận & hoàn tất tương tự trên (`pickup_time`, `pickup_gps_time`, `pickup_gps_lng`, `pickup_gps_lat` — `nullable by design` ở các cột GPS) cùng `time_window_start`, `time_window_end` (`Timestamp – mutable`, lưu ở `Case / Order Table`). Unpivot `(accept_time, pickup_time)` thành `Activity = "Pickup"` (`start` / `complete`).
  3. **`delivery_traj_pkl` (15 cột):** `order_id`, `from_dipan_id`, `aoi_id`, `delivery_user_id`, `from_city_name` ($\rightarrow$ `city_std`), `ds`, `typecode` (`nullable`), `poi_lng`, `poi_lat`, `receipt_time`, `receipt_lng`, `receipt_lat`, `sign_time`, `sign_lng` (`nullable by design` — 100% khuyết), `sign_lat` (`nullable by design` — 100% khuyết). Hệ mét phẳng ẩn danh; join bán phần với `traj_20s` trên `(delivery_user_id, ds) == (postman_id, ds)`.
  4. **`pickup_traj_pkl` (19 cột):** Gồm định danh/vùng/mục tiêu/mốc tiếp nhận & hoàn tất tương tự trên (`accept_gps_lng/lat` `nullable by design` — 100% khuyết; `accept_gps_time` và `got_gps_*` khuyết phân hóa) cùng `book_start_time`, `expect_got_time` (`Timestamp – mutable`).
  5. **`traj_20s` (5 cột):** `ds`, `postman_id`, `gps_time`, `lat`, `lng` (hệ mét phẳng ẩn danh; không có `order_id`; gắn tập đơn mở $O_{\text{active}}(t)$).
  6. **`roads.csv` (12 cột gốc $\rightarrow$ 11 cột sạch):** Đọc bằng `line.split(sep, 11)`; ánh xạ `city -> city_std`, giữ `osm_id`, `code`, `fclass`, `oneway`, `layer`, `bridge`, `tunnel`, chuyển `name`, `ref` thành `has_name`, `has_ref`, trích xuất thông tin hình học từ `geometry` (`EPSG:3857`), và **loại bỏ `maxspeed`** sau khi xử lý đồng nhất cả `'0'` lẫn `NaN`.
* **Trừu tượng hóa sự kiện trên `traj_20s` (Luồng B):** Các tham số phân đoạn/cửa sổ (`v <= 1.0 m/s`, bán kính gom cụm chống GPS jitter thống nhất trong khoảng `15–25 m`, thời lượng dừng tối thiểu `>= 120 s`, cửa sổ đối chiếu quanh mốc hoàn tất `[receipt_time - 60s, sign_time + 60s]`) hiện ở trạng thái **`configurable & unverified — pending Gate C/D`** và sinh nhãn đóng `Receipt`, `Dwell_Wait`, `Arrive_Customer_POI`, `Sign_Complete`.
---

## 1. Bảng 1: `delivery_all` (17 cột gốc — Nhánh CSV Toàn cảnh)

* **Hạt dữ liệu gốc (`Grain`):** `(order_id, ds)` — 1 dòng = 1 đơn hàng giao.
* **Biến đổi chuẩn hóa:** Unpivot `(accept_time, delivery_time)` thành 2 dòng sự kiện (`Activity = "Delivery"`, `Lifecycle ∈ {start, complete}`).

| # | Tên cột gốc | Tên chuẩn hóa | `dtype` chuẩn | Đơn vị / Định dạng | Ngữ nghĩa vận hành | `Nullability` | `Key Role` (Join Rule) | `Provenance` |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `order_id` | `order_id` | `int64` | ID số nguyên | Mã vận đơn giao nội bộ | `NOT NULL` | PK nội bộ (`K6`); **Cấm join `pickup_all`** (`K1`) | `delivery/*.csv` |
| 2 | `region_id` | `region_id` | `int32` | ID số nguyên | Mã phân vùng quản lý | `NOT NULL` | Partition/Group nội bộ CSV (`K3`) | `delivery/*.csv` |
| 3 | `city` | `city_std` | `category` | Chuỗi chuẩn (5 TP) | Tên thành phố chuẩn hóa | `NOT NULL` | Stratification key (`K5`) | Map từ `city` |
| 4 | `courier_id` | `courier_id` | `int32` | ID số nguyên | Mã shipper thực thi | `NOT NULL` | **Valid Join** với `pickup_all` trên `(courier_id, ds)` (`K2a`) | `delivery/*.csv` |
| 5 | `lng` | `lng` / `target_x_m` | `float64` | Độ WGS84 $\rightarrow$ mét `EPSG:3857` | Kinh độ điểm giao mục tiêu | `NOT NULL` (`[15, 140]`) | Spatial projection lên `roads.csv` | `delivery/*.csv` |
| 6 | `lat` | `lat` / `target_y_m` | `float64` | Độ WGS84 $\rightarrow$ mét `EPSG:3857` | Vĩ độ điểm giao mục tiêu | `NOT NULL` (`[15, 140]`) | Spatial projection lên `roads.csv` | `delivery/*.csv` |
| 7 | `aoi_id` | `aoi_id` | `int32` | ID số nguyên | Cụm khu vực mục tiêu | `NOT NULL` | **Valid Join** với `pickup_all` trên `(aoi_id, ds)` (`K4`) | `delivery/*.csv` |
| 8 | `aoi_type` | `aoi_type` | `int16` | Mã phân loại | Phân loại đặc điểm không gian AOI | `NOT NULL` | Feature attribute | `delivery/*.csv` |
| 9 | `accept_time` | `accept_time` | `datetime64[s]` | `CST (UTC+8)` | Mốc hệ thống ghi nhận nhận đơn (`start`) | `NOT NULL` | Event timestamp (`immutable`) | Ghép `"2022-"` |
| 10 | `accept_gps_time` | `accept_gps_time` | `datetime64[s]` | `CST (UTC+8)` | Mốc GPS lúc nhận đơn | `nullable by design` (`1.17–3.04%` YT/JL) | Tie-breaker bậc 1 khi trùng phút (`<= 300s`) | Ghép `"2022-"` |
| 11 | `accept_gps_lng` | `accept_gps_lng` / `accept_x_m` | `float64` | Độ WGS84 $\rightarrow$ mét `EPSG:3857` | Kinh độ GPS lúc nhận đơn | `nullable by design` | Spatial context | `delivery/*.csv` |
| 12 | `accept_gps_lat` | `accept_gps_lat` / `accept_y_m` | `float64` | Độ WGS84 $\rightarrow$ mét `EPSG:3857` | Vĩ độ GPS lúc nhận đơn | `nullable by design` | Spatial context | `delivery/*.csv` |
| 13 | `delivery_time` | `delivery_time` | `datetime64[s]` | `CST (UTC+8)` | Mốc hệ thống ghi nhận hoàn tất giao (`complete`) | `NOT NULL` | Event timestamp (`immutable`) | Ghép `"2022-"` |
| 14 | `delivery_gps_time` | `delivery_gps_time` | `datetime64[s]` | `CST (UTC+8)` | Mốc GPS lúc hoàn tất giao | `NOT NULL` (`0%` null) | Tie-breaker bậc 1 & tính `gps_lag` | Ghép `"2022-"` |
| 15 | `delivery_gps_lng` | `delivery_gps_lng` / `end_x_m` | `float64` | Độ WGS84 $\rightarrow$ mét `EPSG:3857` | Kinh độ GPS lúc hoàn tất giao | `NOT NULL` (`[15, 140]`) | Spatial context & đo `AOI offset` | `delivery/*.csv` |
| 16 | `delivery_gps_lat` | `delivery_gps_lat` / `end_y_m` | `float64` | Độ WGS84 $\rightarrow$ mét `EPSG:3857` | Vĩ độ GPS lúc hoàn tất giao | `NOT NULL` (`[15, 140]`) | Spatial context & đo `AOI offset` | `delivery/*.csv` |
| 17 | `ds` | `ds` | `int16` | `MMDD` (`501–1031`) | Phân vùng ngày vận hành | `NOT NULL` | Composite key `(courier_id, ds)` | `delivery/*.csv` |

---

## 2. Bảng 2: `pickup_all` (19 cột gốc — Nhánh CSV Toàn cảnh)

* **Hạt dữ liệu gốc (`Grain`):** `(order_id, ds)` — 1 dòng = 1 đơn hàng lấy.
* **Biến đổi chuẩn hóa:** Unpivot `(accept_time, pickup_time)` thành `Activity = "Pickup"` (`start` / `complete`); giữ `time_window_start/end` ở `Case / Order Table`.

| # | Tên cột gốc | Tên chuẩn hóa | `dtype` chuẩn | Đơn vị / Định dạng | Ngữ nghĩa vận hành | `Nullability` | `Key Role` (Join Rule) | `Provenance` |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1–8 | `order_id`, `region_id`, `city`, `courier_id`, `lng`, `lat`, `aoi_id`, `aoi_type` | *(Tương đương 8 cột đầu của `delivery_all`)* | `int64/32/16`, `category`, `float64` | ID / `EPSG:3857` | Định danh đơn, vùng, thành phố, shipper, tọa độ mục tiêu lấy hàng | `NOT NULL` | PK `(order_id, ds)`; **Cấm join `delivery_all` trên `order_id`** (`K1`); Join `(courier_id, ds)` (`K2a`) | `pickup/*.csv` |
| 9 | `accept_time` | `accept_time` | `datetime64[s]` | `CST (UTC+8)` | Mốc hệ thống ghi nhận nhận lệnh lấy (`start`) | `NOT NULL` | Event timestamp (`immutable`) | Ghép `"2022-"` |
| 10 | `accept_gps_time` | `accept_gps_time` | `datetime64[s]` | `CST (UTC+8)` | Mốc GPS lúc nhận lệnh | `nullable by design` (`31.26%–51.01%` null) | Tie-breaker bậc 1 (chỉ khi không null) | Ghép `"2022-"` |
| 11–12 | `accept_gps_lng`, `accept_gps_lat` | `accept_x_m`, `accept_y_m` | `float64` | Độ WGS84 $\rightarrow$ mét `EPSG:3857` | Tọa độ GPS lúc nhận lệnh | `nullable by design` (`31.26%–51.01%` null) | Spatial context | `pickup/*.csv` |
| 13 | `pickup_time` | `pickup_time` | `datetime64[s]` | `CST (UTC+8)` | Mốc hệ thống ghi nhận lấy hàng xong (`complete`) | `NOT NULL` | Event timestamp (`immutable`) | Ghép `"2022-"` |
| 14 | `pickup_gps_time` | `pickup_gps_time` | `datetime64[s]` | `CST (UTC+8)` | Mốc GPS lúc lấy hàng xong | `nullable by design` (`16.06%–35.06%` null) | Tie-breaker bậc 1 (chỉ khi không null) | Ghép `"2022-"` |
| 15–16 | `pickup_gps_lng`, `pickup_gps_lat` | `end_x_m`, `end_y_m` | `float64` | Độ WGS84 $\rightarrow$ mét `EPSG:3857` | Tọa độ GPS lúc lấy hàng xong | `nullable by design` (`16.06%–35.06%` null) | Spatial context | `pickup/*.csv` |
| 17 | `time_window_start` | `time_window_start` | `datetime64[s]` | `CST (UTC+8)` | Mốc bắt đầu khung hẹn lấy hàng | `NOT NULL` | `Timestamp – mutable` (Case attribute) | Ghép `"2022-"` |
| 18 | `time_window_end` | `time_window_end` | `datetime64[s]` | `CST (UTC+8)` | Mốc kết thúc khung hẹn lấy hàng (SLA) | `NOT NULL` | `Timestamp – mutable` (Tính `is_late_window`) | Ghép `"2022-"` |
| 19 | `ds` | `ds` | `int16` | `MMDD` (`501–1031`) | Phân vùng ngày vận hành | `NOT NULL` | Composite key `(courier_id, ds)` | `pickup/*.csv` |

---

## 3. Bảng 3 & 4: `delivery_traj_pkl` (15 cột) & `pickup_traj_pkl` (19 cột) — Nhánh Pickle Ẩn danh

* **Hạt dữ liệu gốc:** `(order_id, ds)` — Chỉ phủ `ds` `321–420` (`31` ngày); toàn bộ ID dạng chuỗi băm **MD5 32 ký tự**; tọa độ thuộc **hệ mét phẳng ẩn danh** (cấm ghép `roads.csv` hoặc `*_all`).

| Nhóm cột | `delivery_traj_pkl` (15 cột) | `pickup_traj_pkl` (19 cột) | `dtype` chuẩn | `Nullability` & Quy tắc xử lý |
| :--- | :--- | :--- | :--- | :--- |
| **Định danh & Vùng** | `order_id`, `from_dipan_id`, `aoi_id`, `delivery_user_id`, `from_city_name` ($\rightarrow$ `city_std`), `ds` | `order_id`, `from_dipan_id`, `aoi_id`, `delivery_user_id`, `from_city_name` ($\rightarrow$ `city_std`), `ds` | `string` (MD5), `category`, `int16` | `NOT NULL`. **Valid Partial Join** với `traj_20s` trên `(delivery_user_id, ds) == (postman_id, ds)` (`K2c`, `K2d`). |
| **Phân loại & Mục tiêu** | `typecode`, `poi_lng`, `poi_lat` | `typecode`, `poi_lng`, `poi_lat` | `string`, `float64` (mét ẩn danh) | `typecode` khuyết `0.02%–0.24%` (`nullable`). Lọc tọa độ `!= 0.0`. |
| **Khung giờ hẹn** | *(Không có)* | `book_start_time`, `expect_got_time` | `datetime64[s]` | `Timestamp – mutable` (Case attribute; ghép `"2022-"`). |
| **Mốc & GPS tiếp nhận** | `receipt_time`, `receipt_lng`, `receipt_lat` | `accept_time`, `accept_gps_time`, `accept_gps_lng`, `accept_gps_lat` | `datetime64[s]`, `float64` | Trong `pickup_traj_pkl`: `accept_gps_lng/lat` khuyết **`100.0%`**, `accept_gps_time` khuyết `92.12%–98.67%` (`nullable by design`). |
| **Mốc & GPS hoàn tất** | `sign_time`, `sign_lng`, `sign_lat` | `got_time`, `got_gps_time`, `got_gps_lng`, `got_gps_lat` | `datetime64[s]`, `float64` | Trong `delivery_traj_pkl`: `sign_lng/lat` khuyết **`100.0%`** (`nullable by design`). Trong `pickup_traj_pkl`: `got_gps_*` khuyết `49.80%–92.00%`. |

---

## 4. Bảng 5 & 6: `traj_20s` (5 cột) & `roads.csv` (12 cột gốc / 11 cột sạch)

### 4.1. `traj_20s` (5 cột gốc — Viễn trắc quỹ đạo 20s)
1. `ds` (`int16`, `321–420`, `NOT NULL`): Phân vùng ngày.
2. `postman_id` (`string` MD5 32 ký tự, `NOT NULL`): Khóa shipper (`K2c`, `K2d`).
3. `gps_time` (`datetime64[s]`, ghép `"2022-"`, `NOT NULL`): Dấu thời gian ping GPS (~20s/nhịp).
4. `lat` (`float64`, mét phẳng ẩn danh, `NOT NULL`): Tung độ (lọc nhiễu `(0,0)` bằng `lat > 1000.0`).
5. `lng` (`float64`, mét phẳng ẩn danh, `NOT NULL`): Hoành độ (lọc nhiễu `(0,0)` bằng `lng > 1000.0`).

### 4.2. `roads.csv` (12 cột gốc $\rightarrow$ 11 cột sạch — Đọc bằng `line.split(sep, 11)`)
1. `city` $\rightarrow$ `city_std` (`category`, `NOT NULL`): Khóa thành phố (`K5`).
2. `osm_id` (`int64`, `NOT NULL`): Khóa định danh đoạn đường OpenStreetMap.
3. `code` (`int32`, `NOT NULL`): Mã loại hình học/đường OSM.
4. `fclass` (`category`, `NOT NULL`): Cấp hạng đường (`primary`, `secondary`, `residential`, ...).
5. `oneway` (`category` / `int8`, `NOT NULL`): Chiều lưu thông (`F`, `T`, `B`).
6. `layer` (`int8`, `NOT NULL`): Cao độ tầng cầu/đường.
7. `bridge` (`int8`, `NOT NULL`): Cờ cầu (`0/1`).
8. `tunnel` (`int8`, `NOT NULL`): Cờ hầm (`0/1`).
9. `maxspeed` (**LOẠI BỎ**): Khuyết `98.7%` (`'0'` / `NaN`), vô hiệu hóa hoàn toàn.
10. `name` $\rightarrow$ `has_name` (`int8`, `NOT NULL`): Cờ nhị phân có tên đường (`0/1`) thay cho chuỗi gốc để tiết kiệm RAM.
11. `ref` $\rightarrow$ `has_ref` (`int8`, `NOT NULL`): Cờ nhị phân có mã tuyến (`0/1`).
12. `geometry` (`string` WKT `LINESTRING` trong `EPSG:3857` $\rightarrow$ trích xuất `length_m`, `mid_x_m`, `mid_y_m` kiểu `float64`, `NOT NULL`).