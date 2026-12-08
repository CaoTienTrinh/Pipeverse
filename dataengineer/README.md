# Data Engineering — Multi-Source Data Ingestion & Data Warehouse (`LaDe`)

Hệ thống tiếp nhận dữ liệu đa nguồn, làm sạch, biến đổi, kiểm định chất lượng, nạp chống trùng lặp vào Data Warehouse 4 schema và trích xuất dữ liệu cho Data Mining / AI & Backend API.

- **Tài liệu bàn giao Schema trực tiếp cho Team Backend, Frontend & AI**: xem tại `BACKEND_AI_SCHEMA_GUIDE.md`.

---

## 1. Kiến trúc & Phân công 3 Data Engineers

1. **Người 1 — Thu thập & Lưu trữ thô (`pipeline_1_lade/`, `pipeline_2_external/`, `raw_storage/`, Notebooks `00..02`)**:
   - **Pipeline 1 (`Cainiao-AI/LaDe`)**: Loại trừ 3 tệp cắt mẫu ở thư mục gốc (`delivery_five_cities.csv`, `pickup_five_cities.csv`, `courier_detailed_trajectory.zip`), kiểm kê streaming `manifest.csv` + `raw.sha256`, kiểm chứng quy tắc khóa `K1..K6` và trích xuất batch vào Raw Storage.
   - **Pipeline 2 (`OpenStreetMap Overpass API` & `Open-Meteo Archive API`)**: Thu thập điểm POI đô thị (tự động chuyển mirror dự phòng khi quá tải) và thời tiết lịch sử theo giờ năm `2022`. Cô lập lỗi hoàn toàn với Pipeline 1 (`AC-09`).
2. **Người 2 — Xử lý & Kiểm định Chất lượng (`processing/`, `quality/`, `configs/schemas/`, `configs/rules/`, Notebooks `03..05`)**:
   - **Cleaning (`Task 4`)**: Trim chuỗi, chuẩn hóa token rỗng, tôn trọng các cột `nullable_by_design`, khử trùng trong batch và đối soát dòng tuyệt đối (`rows_input == rows_cleaned + rows_rejected + rows_duplicates_removed`, `AC-05`).
   - **Transformation (`Task 5`)**: Chuẩn hóa `city_std` (`K5`), chuyển cột `ds` gốc sang ngày chuẩn SQL `DATE` (`order_date`, `obs_date`, `traj_date`), chuẩn hóa cột thời gian rõ nghĩa nghiệp vụ (`accept_time`, `delivery_time`, `pickup_time`, `gps_time`), quy đổi `EPSG:3857 -> WGS84`, bù tốc độ đường theo `fclass` (`AC-06`).
   - **Validation & Quarantine (`Task 6`)**: Tách dòng vi phạm sang `data/quarantine/` kèm lý do; từ chối cả Batch nếu tỷ lệ lỗi vượt ngưỡng (`batch_fail_threshold`, mặc định `5%`, `AC-07`).
3. **Người 3 — Hạ tầng Chung, Data Warehouse & Data Selection (`common/`, `warehouse/`, `selection/`, `sql/`, Notebooks `06, 07, 99`)**:
   - **Data Warehouse (`Task 7`)**: 4 schema chuẩn (`staging`, `source_lade`, `source_external`, `metadata`), đánh sẵn `INDEX` và 3 SQL Views (`vw_daily_city_kpi`, `lade_weather_combined`, `lade_osm_combined`), tương thích đồng thời **PostgreSQL 16+** và **DuckDB cục bộ (`<= 512MB RAM`)**. Chống trùng lặp tự động ở tầng Warehouse bằng `ON CONFLICT (primary_key) DO UPDATE` (`AC-08`, `AC-14`).
   - **Data Selection (`Task 8`)**: Xuất tự do ra `data/selected/` theo 3 kịch bản: (1) Chỉ Pipeline 1, (2) Chỉ Pipeline 2, (3) Kết hợp đa nguồn (`AC-11`, `AC-12`).

---

## 2. Quy ước Chuẩn Đã Chốt Giữa 3 Data Engineers

### 2.1. Định dạng `batch_id`, `metadata.json` và 6 Trạng thái Batch
- **Định dạng `batch_id`**: `<source>_<tag>_<YYYYMMDD>_<HHMMSS>` (ví dụ: `lade_delivery_jilin_20261208_003000`, `openstreetmap_yantai_20261208_003015`, `weather_jilin_20261208_003025`).
- **Các trường chuẩn trong `metadata.json` tại Raw Storage**:
  `batch_id`, `pipeline_id`, `source_name`, `source_type`, `dataset_group`, `ingestion_time`, `files` (`path`, `format`, `size_bytes`, `checksum_sha256`, `schema_hash`), `record_count`, `status`, `error_message`, `extra`.
- **Định dạng lưu trữ & múi giờ chuẩn**: Toàn bộ tệp trung gian và đầu ra dùng **Apache Parquet (nén `snappy`)**; toàn bộ cột thời gian chuẩn hóa về **`TIMESTAMPTZ` (`+08:00`, `Asia/Shanghai`)**.
- **6 trạng thái vòng đời của một Batch**:
  `stored` -> `cleaned` -> `transformed` -> `validated` -> `loaded` (hoặc `failed` nếu dừng do lỗi).

### 2.2. Bảng & Khóa Chính Trong 4 Schema Data Warehouse
- `source_lade.delivery_data` — PK: `(city_std, order_id)`
- `source_lade.pickup_data` — PK: `(city_std, order_id)`
- `source_lade.road_network` — PK: `(city_std, osm_id)`
- `source_lade.courier_trajectory` — PK: `(postman_id, gps_time)`
- `source_external.geographic_data` — PK: `(osm_type, osm_id)`
- `source_external.weather_data` — PK: `(city_std, obs_time)`
- `metadata.{data_sources, ingestion_batches, ingestion_logs, quarantine_records}`
- Views: `source_lade.vw_daily_city_kpi`, `source_lade.lade_weather_combined`, `source_lade.lade_osm_combined`

---

## 3. Lệnh Chạy Nhanh Từ Đầu Đến Cuối

```powershell
$env:PYTHONPATH="dataengineer/src"

# Bước 1: Kiểm kê dữ liệu LaDe, kiểm tra SHA-256 và quy tắc khóa K1..K6 (tương đương Notebook 00)
.\.venv\Scripts\python.exe -m dataengineer.pipeline_1_lade.inspect_files --config dataengineer/configs/contract.yaml --sample

# Bước 2: Chạy toàn bộ Pipeline 1 + Pipeline 2 (Crawl OSM & Open-Meteo) -> Clean -> Transform -> Validate -> Warehouse -> Selection
.\.venv\Scripts\python.exe -m dataengineer.processing.runner --config dataengineer/configs/contract.yaml --sample

# Bước 3: Chạy kiểm thử tự động Pytest (bao gồm test chống trùng lặp Crawl/Warehouse)
.\.venv\Scripts\python.exe -m pytest dataengineer/tests -v
```
