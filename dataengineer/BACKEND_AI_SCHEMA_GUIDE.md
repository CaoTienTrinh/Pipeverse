# Tài Liệu Bàn Giao Database Schema Cho Team Backend, Frontend & AI

Tài liệu đặc tả cấu trúc **PostgreSQL Database dùng chung** do nhóm **Data Engineering (DE)** khởi tạo và nạp dữ liệu sạch, phục vụ trực tiếp cho **Team Backend (FastAPI + SQLAlchemy/Alembic)**, **Team Frontend (Dashboard & Map)** và **Team AI / Data Mining** (đồng thời sẵn sàng mở rộng lên Data Warehouse về sau).

---

## 1. Phân Chia Schema Trên PostgreSQL Dùng Chung (Tránh Xung Đột Alembic)

Cả nhóm dùng chung 1 chuỗi kết nối PostgreSQL (`DATABASE_URL` trong `.env` / Docker Compose) và tách biệt không gian làm việc theo từng `SCHEMA` để không đụng bảng nhau:

| Schema Trong PostgreSQL | Đơn Vị Sở Hữu | Cách Dùng Của Team Backend & AI | Mục Đích Sử Dụng |
| :--- | :---: | :---: | :--- |
| **`public`** | **Team Backend** | Toàn quyền (`CREATE / CRUD / Alembic`) | Backend tự tạo và quản lý các bảng web (`users`, `roles`, `prediction_history`...). |
| **`source_lade`** | **Team DE** | **Chỉ đọc (`SELECT`)** | 4 bảng dữ liệu giao nhận LaDe + 1 bảng tổng hợp vật lý (`lade_osm_combined`) + 2 `VIEW` cho Dashboard. |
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
| **[NHÓM 1 — AI INPUT]**<br/>*(Biết ngay lúc nhận đơn, được đưa vào Model dự đoán ETA)* | `city_std` | `VARCHAR NOT NULL` | Tên thành phố chuẩn (xem bảng Enum Mục 4). |
| | `order_id` | `VARCHAR NOT NULL` | Mã đơn giao hàng (Khóa chính cùng với `city_std`). |
| | `order_date` | `DATE NOT NULL` | Ngày đơn hàng chuẩn `YYYY-MM-DD` (khớp trực tiếp ô chọn ngày của Frontend). |
| | `region_id` | `BIGINT NOT NULL` | Mã trạm / khu vực giao hàng. |
| | `courier_id` | `BIGINT NOT NULL` | Mã shipper thực hiện. |
| | `aoi_id`, `aoi_type` | `BIGINT NOT NULL` | Mã cụm tòa nhà giao hàng (`AOI`) và phân loại cụm (`0..15`, xem Mục 4). |
| | `lng`, `lat` | `DOUBLE PRECISION NOT NULL` | Kinh độ, vĩ độ điểm nhận hàng của khách (`WGS84`). |
| | `accept_time` | `TIMESTAMPTZ NOT NULL` | Thời điểm shipper nhận đơn (`2022-MM-DD HH:MM:SS+08:00`, múi giờ `Asia/Shanghai`). |
| | `accept_gps_lng`, `accept_gps_lat` | `DOUBLE PRECISION` | Tọa độ GPS shipper lúc nhận đơn *(có thể `NULL` khi shipper tắt GPS)*. |
| | `has_accept_gps` | `BOOLEAN NOT NULL` | Cờ lọc nhanh các dòng có GPS lúc nhận đơn để vẽ bản đồ. |
| | `distance_km` | `DOUBLE PRECISION` | Khoảng cách chim bay (km) từ `accept_gps` tới điểm khách *(có thể `NULL` nếu thiếu `accept_gps`)*. |
| **[NHÓM 2 — AI TARGET & LỊCH SỬ]**<br/>*(Chỉ biết sau khi giao xong — **CẤM** đưa vào Input dự đoán ETA)* | `delivery_time` | `TIMESTAMPTZ NOT NULL` | Thời điểm giao hàng thành công (`+08:00 Asia/Shanghai`). |
| | `delivery_gps_lng`, `delivery_gps_lat` | `DOUBLE PRECISION` | Tọa độ GPS lúc giao xong *(có thể `NULL`)*. |
| | `has_delivery_gps` | `BOOLEAN NOT NULL` | Cờ báo có GPS lúc giao xong. |
| | `duration_minutes` | `DOUBLE PRECISION NOT NULL` | **[Nhãn mục tiêu AI ETA]** Số phút giao hàng (`delivery_time - accept_time`). |
| | `is_overnight_rollover` | `BOOLEAN NOT NULL` | Cờ đánh dấu đơn để qua đêm (`> 1440` phút). |
| **[NHÓM 3 — METADATA DE]** | `batch_id`, `source_file`, `loaded_at` | `VARCHAR` / `TIMESTAMPTZ` | Truy vết mã lô nạp, file nguồn và thời điểm nạp vào kho. |

### 2.2. `source_lade.pickup_data` — Đơn Lấy Hàng Có Hẹn Giờ SLA (`PK: (city_std, order_id)`)
- **Index đã đánh sẵn**: `(city_std, order_date)`, `(city_std, region_id)`, `(city_std, aoi_id)`.
- Cấu trúc tương tự `delivery_data`:
  - **Thuộc `[NHÓM 1 — AI INPUT]`**: Thêm `time_window_start TIMESTAMPTZ` và `time_window_end TIMESTAMPTZ` (khung giờ khách hẹn lấy hàng, `+08:00`).
  - **Thuộc `[NHÓM 2 — AI TARGET & LỊCH SỬ]`**: Dùng `pickup_time TIMESTAMPTZ`, `pickup_gps_lng`, `pickup_gps_lat`, `has_pickup_gps`, `duration_minutes`, `sla_buffer_minutes DOUBLE PRECISION` (âm nếu trễ hẹn) và **`is_sla_breached BOOLEAN NOT NULL`** (**[Nhãn mục tiêu AI cảnh báo trễ SLA]**).

### 2.3. Các Bảng Hạ Tầng Giao Thông, Thời Tiết, Địa Lý & Quản Trị
1. **`source_lade.road_network`** (`PK: (city_std, osm_id)`): `city_std`, `osm_id`, `fclass`, `oneway`, `bridge`, `tunnel`, `assumed_speed_kmh`, `length_m`, `travel_time_sec`, `start_lng_wgs84`, `start_lat_wgs84`, `end_lng_wgs84`, `end_lat_wgs84`, `geometry_wkt_3857`.
2. **`source_lade.courier_trajectory`** (`PK: (postman_id, gps_time)`): `postman_id` (MD5 ẩn danh), `traj_date DATE`, `gps_time TIMESTAMPTZ`, `x_local_m`, `y_local_m` *(hệ tọa độ mét ẩn danh độc lập, không vẽ chung lên bản đồ WGS84)*.
3. **`source_external.weather_data`** (`PK: (city_std, obs_time)`): `city_std`, `obs_time TIMESTAMPTZ`, **`obs_date DATE`**, **`obs_hour INTEGER`** (`0..23`), `temperature_c`, `humidity_pct`, `precipitation_mm`, `wind_speed_kmh`, `is_rainy BOOLEAN`.
4. **`source_external.geographic_data`** (`PK: (osm_type, osm_id)`): `osm_type`, `osm_id`, `city_std`, `lat`, `lng`, `place_name`, `category`, `subcategory`.
5. **Schema `metadata`**: `metadata.data_sources`, `metadata.ingestion_batches`, `metadata.ingestion_logs`, `metadata.quarantine_records`.

---

## 3. Bảng Tổng Hợp Vật Lý & Các `VIEW` Dựng Sẵn Cho Backend API

### (1) Bảng Tổng Hợp Vật Lý `source_lade.lade_osm_combined` *(Materialized Summary Table — Phản Hồi `< 5ms`)*
- Để tránh tính khoảng cách Haversine trực tiếp mỗi lần Backend gọi Map API, DE đã lưu sẵn kết quả vào bảng vật lý `source_lade.lade_osm_combined` (`PK: (city_std, aoi_id)` + `INDEX (city_std, total_orders)`) và tự động làm mới nguyên tử sau mỗi đợt nạp batch LaDe hoặc OpenStreetMap.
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

### (2) View Tổng Quan KPI Theo Thành Phố & Ngày (`source_lade.vw_daily_city_kpi`)
```sql
SELECT city_std, order_date, task_type, total_orders, active_couriers,
       avg_duration_min, overnight_orders, sla_breached_orders
FROM source_lade.vw_daily_city_kpi
WHERE city_std = 'Jilin'
  AND order_date BETWEEN DATE '2022-06-01' AND DATE '2022-06-30'
ORDER BY order_date, task_type;
```

### (3) View Thời Tiết vs Thời Gian Giao Hàng (`source_lade.lade_weather_combined`)
```sql
SELECT city_std, order_date, obs_hour, task_type, orders_accepted,
       ROUND(avg_duration_min, 2) AS avg_duration_min,
       temperature_c, precipitation_mm, is_rainy
FROM source_lade.lade_weather_combined
WHERE city_std = 'Yantai' AND temperature_c IS NOT NULL
ORDER BY order_date, obs_hour;
```

### (4) Câu SQL Chuẩn Ghép Đơn Hàng + Thời Tiết Lúc Nhận Đơn Cho Team AI (Không Rò Rỉ Nhãn)
```sql
SELECT
    -- === FEATURES ĐẦU VÀO CHO MODEL AI ===
    d.city_std, d.order_date, d.region_id, d.courier_id, d.aoi_id, d.aoi_type,
    d.lng, d.lat, d.accept_time,
    CAST(EXTRACT(HOUR FROM (d.accept_time AT TIME ZONE 'Asia/Shanghai')) AS INTEGER) AS accept_hour,
    d.has_accept_gps, d.distance_km,
    w.temperature_c, w.humidity_pct, w.precipitation_mm, w.wind_speed_kmh, w.is_rainy,
    -- === TARGET LABEL ===
    d.duration_minutes
FROM source_lade.delivery_data d
LEFT JOIN source_external.weather_data w
    ON d.city_std = w.city_std
   AND d.order_date = w.obs_date
   AND CAST(EXTRACT(HOUR FROM (d.accept_time AT TIME ZONE 'Asia/Shanghai')) AS INTEGER) = w.obs_hour;
```

---

## 4. Danh Sách Hằng Số & Giá Trị Chuẩn (Enum / Categorical Features) Cho Frontend & AI

> **Lưu ý quan trọng về phân biệt chữ hoa/thường (Case-Sensitive):** Giá trị `city_std` lưu trong DB là **Title Case** (`'Hangzhou'`, không phải `'hangzhou'`). Frontend cần gửi đúng giá trị bên dưới lên bộ lọc API (hoặc Backend chuẩn hóa input trước khi query).

| Tên Cột | Bảng Áp Dụng | Danh Sách Giá Trị Chuẩn Trong Database | Gợi Ý Dùng Cho Frontend & Team AI |
| :--- | :--- | :--- | :--- |
| **`city_std`** | Tất cả bảng chính & Views | `Chongqing`, `Hangzhou`, `Shanghai`, `Yantai`, `Jilin` *(5 đô thị)* | **Frontend**: Dropdown chọn thành phố.<br/>**AI**: One-Hot Encoding (5 lớp cố định). |
| **`aoi_type`** | `delivery_data`, `pickup_data` | Số nguyên phân loại **`0..15`** *(đã ghi nhận thực tế: `0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15`)* | **Frontend**: Bộ lọc loại khu vực.<br/>**AI**: **Biến phân loại (Categorical)** — dùng One-Hot / Target Encoding hoặc Embedding, KHÔNG chuẩn hóa như số liên tục. |
| **`task_type`** | `vw_daily_city_kpi`, `lade_weather_combined` | `delivery`, `pickup` | **Frontend**: Tab/Toggle chuyển giữa Đơn giao và Đơn lấy. |
| **`category`** *(OSM)* | `source_external.geographic_data` | `amenity`, `shop` *(dự phòng: `poi`)* | **Frontend**: Layer toggle trên bản đồ (Tiện ích vs Cửa hàng).<br/>**AI**: One-Hot / đếm số lượng theo nhóm (`amenity_count`, `shop_count`). |
| **`subcategory`** *(OSM)* | `source_external.geographic_data` | Giá trị mở theo tag OSM (phổ biến: `restaurant`, `cafe`, `bank`, `school`, `hospital`, `parking`, `fuel`, `post_office`, `convenience`, `supermarket`, `clothes`, `bakery`; có thể `NULL`) | **AI**: High-cardinality -> khuyến nghị giữ top-K nhãn phổ biến, gom phần còn lại vào `other` hoặc dùng Frequency/Target Encoding. |
| **`osm_type`** | `source_external.geographic_data` | `node`, `way`, `relation` *(truy vấn Overpass hiện lấy `node`)* | Dùng kết hợp cùng `osm_id` làm khóa chính duy nhất. |
| **`fclass`** *(Đường bộ)* | `source_lade.road_network` | **21 lớp chữ thường**: `motorway`, `motorway_link`, `trunk`, `trunk_link`, `primary`, `primary_link`, `secondary`, `secondary_link`, `tertiary`, `tertiary_link`, `unclassified`, `residential`, `living_street`, `service`, `cycleway`, `track`, `path`, `footway`, `pedestrian`, `steps`, `unknown` | **Frontend**: Tô màu nét đường theo cấp đường.<br/>**AI**: Gom nhóm theo tốc độ hoặc Target Encoding. |
| **`oneway`** | `source_lade.road_network` | `B` (2 chiều), `F` (1 chiều thuận), `T` (1 chiều nghịch) | Thuộc tính đồ thị định tuyến đường bộ. |
| **`bridge`**, **`tunnel`** | `source_lade.road_network` | `T` (Có), `F` (Không) | Cờ phân loại hạ tầng cầu/hầm. |
| **`status`** *(Batch)* | `metadata.ingestion_batches` | `stored`, `cleaned`, `transformed`, `validated`, `loaded`, `failed` | **Frontend**: Badge màu trạng thái ở trang quản trị lịch sử nạp dữ liệu. |
| **`source_name`** / **`pipeline_id`** | `metadata.data_sources`, `metadata.ingestion_batches` | `lade` (`pipeline_1`), `openstreetmap` (`pipeline_2`), `weather` (`pipeline_2`) | **Frontend**: Bộ lọc nguồn dữ liệu ở trang Admin. |
