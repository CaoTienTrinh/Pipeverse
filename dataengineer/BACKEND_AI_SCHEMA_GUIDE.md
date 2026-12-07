# Tài Liệu Bàn Giao Database Schema Cho Team Backend, Frontend & AI

Tài liệu đặc tả cấu trúc PostgreSQL Data Warehouse do nhóm **Data Engineering (DE)** khởi tạo và nạp dữ liệu sạch, phục vụ trực tiếp cho **Team Backend (FastAPI + SQLAlchemy/Alembic)**, **Team Frontend (Dashboard & Map)** và **Team AI / Data Mining**.

---

## 1. Phân Quyền Schema Trên PostgreSQL (Tránh Xung Đột Alembic)

| Schema Trong PostgreSQL | Đơn Vị Sở Hữu | Quyền Của Team Backend & AI | Mục Đích Sử Dụng |
| :--- | :---: | :---: | :--- |
| **`public`** | **Team Backend** | Toàn quyền (`CREATE / CRUD / Alembic`) | Backend tự tạo và chạy migration cho các bảng `users`, `roles`, `prediction_history`... |
| **`source_lade`** | **Team DE** | **Chỉ đọc (`SELECT`)** | 4 bảng dữ liệu giao nhận LaDe đã chuẩn hóa + 3 bảng `VIEW` tổng hợp sẵn cho Dashboard & Bản đồ. |
| **`source_external`** | **Team DE** | **Chỉ đọc (`SELECT`)** | 2 bảng dữ liệu cào tự động: Điểm tiện ích đô thị (`OpenStreetMap`) và Thời tiết theo giờ (`Open-Meteo`). |
| **`metadata`** | **Team DE** | **Chỉ đọc (`SELECT`)** | Lịch sử các đợt nạp dữ liệu (`ingestion_batches`), danh sách nguồn (`data_sources`), log & dòng lỗi (`quarantine_records`). |
| **`staging`** | **Team DE** | *Bỏ qua (không sử dụng)* | Bảng đệm tạm nội bộ của DE khi chạy `Upsert` chống trùng lặp (luôn rỗng sau khi nạp xong). |

---

## 2. Chi Tiết Các Bảng Dữ Liệu Chính & Ranh Giới Cho Team AI

### 2.1. `source_lade.delivery_data` — Đơn Giao Hàng (`PK: (city_std, order_id)`)
- **Lưu ý khóa**: `order_id` của `delivery_data` độc lập hoàn toàn với `order_id` của `pickup_data` (**không `JOIN` hai bảng này qua `order_id`**).
- **Index đã đánh sẵn**: `(city_std, order_date)`, `(city_std, region_id)`, `(city_std, aoi_id)`.

| Nhóm Cột & Ranh Giới AI | Tên Trường | Kiểu SQL | Ý Nghĩa |
| :--- | :--- | :--- | :--- |
| **[NHÓM 1 — AI INPUT]**<br/>*(Biết ngay lúc nhận đơn, được đưa vào Model dự đoán ETA)* | `city_std` | `VARCHAR NOT NULL` | Tên thành phố chuẩn: `Chongqing`, `Hangzhou`, `Shanghai`, `Yantai`, `Jilin`. |
| | `order_id` | `VARCHAR NOT NULL` | Mã đơn giao hàng (Khóa chính cùng với `city_std`). |
| | `order_date` | `DATE NOT NULL` | Ngày đơn hàng chuẩn `YYYY-MM-DD` (khớp trực tiếp ô chọn ngày của Frontend). |
| | `region_id` | `BIGINT NOT NULL` | Mã trạm / khu vực giao hàng. |
| | `courier_id` | `BIGINT NOT NULL` | Mã shipper thực hiện. |
| | `aoi_id`, `aoi_type` | `BIGINT NOT NULL` | Mã cụm tòa nhà giao hàng (`AOI`) và phân loại cụm (`0..15`). |
| | `lng`, `lat` | `DOUBLE PRECISION NOT NULL` | Kinh độ, vĩ độ điểm nhận hàng của khách (`WGS84`). |
| | `accept_time` | `TIMESTAMP NOT NULL` | Thời điểm shipper nhận đơn (`2022-MM-DD HH:MM:SS`). |
| | `accept_gps_lng`, `accept_gps_lat` | `DOUBLE PRECISION` | Tọa độ GPS shipper lúc nhận đơn *(có thể `NULL` khi shipper tắt GPS)*. |
| | `has_accept_gps` | `BOOLEAN NOT NULL` | Cờ lọc nhanh các dòng có GPS lúc nhận đơn để vẽ bản đồ. |
| | `distance_km` | `DOUBLE PRECISION` | Khoảng cách chim bay (km) từ `accept_gps` tới điểm khách *(có thể `NULL` nếu thiếu `accept_gps`)*. |
| **[NHÓM 2 — AI TARGET & LỊCH SỬ]**<br/>*(Chỉ biết sau khi giao xong — **CẤM** đưa vào Input dự đoán ETA)* | `delivery_time` | `TIMESTAMP NOT NULL` | Thời điểm giao hàng thành công. |
| | `delivery_gps_lng`, `delivery_gps_lat` | `DOUBLE PRECISION` | Tọa độ GPS lúc giao xong *(có thể `NULL`)*. |
| | `has_delivery_gps` | `BOOLEAN NOT NULL` | Cờ báo có GPS lúc giao xong. |
| | `duration_minutes` | `DOUBLE PRECISION NOT NULL` | **[Nhãn mục tiêu AI ETA]** Số phút giao hàng (`delivery_time - accept_time`). |
| | `is_overnight_rollover` | `BOOLEAN NOT NULL` | Cờ đánh dấu đơn để qua đêm (`> 1440` phút). |
| **[NHÓM 3 — METADATA DE]** | `batch_id`, `source_file`, `loaded_at` | `VARCHAR` / `TIMESTAMP` | Truy vết mã lô nạp, file nguồn và thời điểm nạp vào kho. |

---

### 2.2. `source_lade.pickup_data` — Đơn Lấy Hàng Có Hẹn Giờ SLA (`PK: (city_std, order_id)`)
- **Index đã đánh sẵn**: `(city_std, order_date)`, `(city_std, region_id)`, `(city_std, aoi_id)`.
- Cấu trúc tương tự `delivery_data`, với các trường nghiệp vụ lấy hàng rõ ràng:
  - **Thuộc `[NHÓM 1 — AI INPUT]`**: Thêm `time_window_start TIMESTAMP` và `time_window_end TIMESTAMP` (khung giờ khách hẹn tới lấy hàng, biết trước khi hoàn thành).
  - **Thuộc `[NHÓM 2 — AI TARGET & LỊCH SỬ]`**: Dùng `pickup_time TIMESTAMP`, `pickup_gps_lng`, `pickup_gps_lat`, `has_pickup_gps`, `duration_minutes`, `sla_buffer_minutes DOUBLE PRECISION` (số phút còn dư trước hạn hẹn, âm nếu trễ) và **`is_sla_breached BOOLEAN NOT NULL`** (**[Nhãn mục tiêu AI cảnh báo trễ SLA]**).

---

### 2.3. Các Bảng Hạ Tầng Giao Thông & Bối Cảnh Bên Ngoài

1. **`source_lade.road_network`** (`PK: (city_std, osm_id)`):
   - Trường chính: `city_std`, `osm_id`, `fclass` (loại đường), `oneway`, `bridge`, `tunnel`, `assumed_speed_kmh` (vận tốc km/h), `length_m` (chiều dài mét), `travel_time_sec`, `start_lng_wgs84`, `start_lat_wgs84`, `end_lng_wgs84`, `end_lat_wgs84` (tọa độ 2 đầu đoạn đường chuẩn `WGS84` cho bản đồ Frontend), `geometry_wkt_3857`.
2. **`source_lade.courier_trajectory`** (`PK: (postman_id, gps_time)`):
   - Trường chính: `postman_id` (mã MD5 ẩn danh), `traj_date DATE`, `gps_time TIMESTAMP`, `x_local_m`, `y_local_m` *(hệ tọa độ mét ẩn danh độc lập, chỉ dùng phân tích tốc độ di chuyển, không vẽ chung lên bản đồ WGS84)*.
3. **`source_external.weather_data`** (`PK: (city_std, obs_time)` — dữ liệu từ Open-Meteo):
   - Trường chính: `city_std`, `obs_time TIMESTAMP`, **`obs_date DATE`** *(khớp trực tiếp với `order_date`)*, **`obs_hour INTEGER`** (`0..23`), `temperature_c`, `humidity_pct`, `precipitation_mm`, `wind_speed_kmh`, `is_rainy BOOLEAN`.
4. **`source_external.geographic_data`** (`PK: (osm_type, osm_id)` — dữ liệu từ OpenStreetMap Overpass):
   - Trường chính: `osm_type`, `osm_id`, `city_std`, `lat`, `lng` (`WGS84`), `place_name`, `category` (`amenity` | `shop`), `subcategory` (`post_office`, `convenience`, `supermarket`...).
5. **Schema `metadata` (cho API Quản lý Dữ liệu & Lịch sử Xử lý của Backend)**:
   - `metadata.data_sources` (`source_name`, `pipeline_id`, `source_type`, `description`, `registered_at`)
   - `metadata.ingestion_batches` (`batch_id`, `pipeline_id`, `source_name`, `dataset_group`, `record_count`, `status`, `error_message`, `ingested_at`)
   - `metadata.quarantine_records` (`quarantine_id`, `batch_id`, `table_name`, `record_key`, `rule_violated`, `reason`, `quarantined_at`)

---

## 3. Ba Bảng `VIEW` Dựng Sẵn & Câu Lệnh SQL Mẫu Cho Backend API

Team Backend có thể `SELECT` trực tiếp từ 3 View sau mà không cần tự viết câu lệnh `JOIN` phức tạp:

### (1) API Tổng Quan KPI Theo Thành Phố & Ngày (`source_lade.vw_daily_city_kpi`)
```sql
SELECT city_std, order_date, task_type, total_orders, active_couriers,
       avg_duration_min, overnight_orders, sla_breached_orders
FROM source_lade.vw_daily_city_kpi
WHERE city_std = 'Jilin'
  AND order_date BETWEEN DATE '2022-06-01' AND DATE '2022-06-30'
ORDER BY order_date, task_type;
```

### (2) API Biểu Đồ Ảnh Hưởng Thời Tiết Tới Thời Gian Giao Hàng (`source_lade.lade_weather_combined`)
```sql
SELECT city_std, order_date, obs_hour, task_type, orders_accepted,
       ROUND(avg_duration_min, 2) AS avg_duration_min,
       temperature_c, precipitation_mm, is_rainy
FROM source_lade.lade_weather_combined
WHERE city_std = 'Yantai' AND temperature_c IS NOT NULL
ORDER BY order_date, obs_hour;
```

### (3) API Bản Đồ Cụm Giao Hàng AOI & Mật Độ Tiện Ích Xung Quanh (`source_lade.lade_osm_combined`)
```sql
SELECT city_std, aoi_id, region_id, dominant_aoi_type,
       centroid_lat, centroid_lng, total_orders,
       ROUND(avg_duration_min, 2) AS avg_duration_min,
       nearby_osm_amenities_1km, amenity_count, shop_count
FROM source_lade.lade_osm_combined
WHERE city_std = 'Jilin'
ORDER BY total_orders DESC
LIMIT 200;
```

### (4) Câu SQL Chuẩn Ghép Đơn Hàng + Thời Tiết Lúc Nhận Đơn Cho Team AI (Không Rò Rỉ Nhãn)
```sql
SELECT
    -- === FEATURES ĐẦU VÀO CHO MODEL AI ===
    d.city_std, d.order_date, d.region_id, d.courier_id, d.aoi_id, d.aoi_type,
    d.lng, d.lat, d.accept_time,
    EXTRACT(HOUR FROM d.accept_time) AS accept_hour,
    d.has_accept_gps, d.distance_km,
    w.temperature_c, w.humidity_pct, w.precipitation_mm, w.wind_speed_kmh, w.is_rainy,
    -- === TARGET LABEL ===
    d.duration_minutes
FROM source_lade.delivery_data d
LEFT JOIN source_external.weather_data w
    ON d.city_std = w.city_std
   AND d.order_date = w.obs_date
   AND CAST(EXTRACT(HOUR FROM d.accept_time) AS INTEGER) = w.obs_hour;
```
