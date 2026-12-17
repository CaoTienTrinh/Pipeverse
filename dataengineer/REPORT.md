# Tài Liệu Tổng Thể — Pipeverse Data Engineer (All-in-One)

Tài liệu hợp nhất duy nhất cho phân hệ **Pipeverse Data Engineer** (`dataengineer/`), gộp trọn bộ kiến trúc, 2 luồng pipeline, công thức xử lý dữ liệu, Data Quality/Schema Drift/Quarantine, 8 Use Case phân tích giao nhận (`BE-18` → `BE-25`), hướng dẫn cài đặt & sử dụng, đồng bộ đa máy (MinIO/DuckDB/DVC/Prefect) và Runbook xử lý sự cố.

### Mục lục
1. [Tổng quan hệ thống (Executive Summary)](#1-tổng-quan-hệ-thống-executive-summary)
2. [Kiến trúc Lakehouse (Architecture)](#2-kiến-trúc-lakehouse-architecture)
3. [Hai luồng Pipeline, Xử lý dữ liệu & Data Quality](#3-hai-luồng-pipeline-xử-lý-dữ-liệu--data-quality)
4. [Danh mục Use Case & API Phân tích (`BE-18` → `BE-25`)](#4-danh-mục-use-case--api-phân-tích)
5. [Hướng dẫn cài đặt & sử dụng thực tế (Step-by-Step)](#5-hướng-dẫn-cài-đặt--sử-dụng-thực-tế-step-by-step)
6. [Đồng bộ đa máy (MinIO + DuckDB + DVC + Prefect)](#6-đồng-bộ-đa-máy-minio--duckdb--dvc--prefect)
7. [Runbook Vận hành & Xử lý sự cố (Troubleshooting)](#7-runbook-vận-hành--xử-lý-sự-cố-troubleshooting)
8. [Phụ lục: Toàn bộ 32 API Endpoints & 7 Prefect Deployments](#8-phụ-lục-toàn-bộ-32-api-endpoints--7-prefect-deployments)

---

## 1. Tổng quan hệ thống (Executive Summary)

Hệ thống `dataengineer/` được xây dựng theo mô hình **Modern Data Lakehouse (Medallion Architecture)** chạy hoàn toàn cục bộ qua Docker Compose và đồng bộ dữ liệu phiên bản hóa giữa nhiều máy phát triển bằng Git + DVC + MinIO.

| Hạng mục | Thông số hiện tại |
|---|---|
| **Ngôn ngữ & Quản lý gói** | Python `3.12`, Poetry (`pyproject.toml` + `poetry.lock`) |
| **Data Processing & OLAP** | Polars `2.2.0`, DuckDB `2.0.1`, NumPy, Pandas `3.1.2` |
| **Object Storage & Versioning** | MinIO (S3-compatible) + DVC `3.67.1` (`storage/warehouse.duckdb.dvc`) |
| **Orchestration** | Prefect `3.8.8` (**7 Deployments** khai báo tại `prefect.yaml`) |
| **Serving & Webhook API** | FastAPI `0.149.0` (**32 Endpoints** chia làm 8 nhóm chức năng; đã gỡ raw SQL API để chống SQL/LFI) |
| **Data Pipelines** | **Pipeline 1:** LaDe Logistics (`Raw → Bronze → Quarantine → Silver → Gold`)<br>**Pipeline 2:** External Crawlers (OpenStreetMap Overpass & Open-Meteo Archive/Forecast) |
| **Kiểm thử tự động** | **16/16 pytest tests PASS** (Extractors, Medallion `BE-18..25`, Quality/Drift, External Crawlers) |

---

## 2. Kiến trúc Lakehouse (Architecture)

### 2.1. Sơ đồ kiến trúc tổng thể

```mermaid
flowchart LR
    subgraph Sources["1. Nguồn dữ liệu đầu vào"]
        S1["LaDe Dataset<br/>(CSV/TSV, Pickle .pkl.xz,<br/>ZIP/GZ/XZ, Road WKT)"]
        S2["External Webhook Upload<br/>(Service ngoài đẩy file nén)"]
        S3["Open-Meteo API<br/>(Archive & Forecast Weather)"]
        S4["OpenStreetMap Overpass API<br/>(POI & Hạ tầng đô thị)"]
    end

    subgraph Ingestion["2. Ingestion & Orchestration (Prefect 3.8.8 + FastAPI Webhooks)"]
        P1["Pipeline 1: Lossless Sync<br/>Magic-byte Decompressor<br/>File/Type Detector<br/>Schema Extractor"]
        P2["Pipeline 2: External Crawlers<br/>Grid Tiling + Mirror Fallback<br/>Retry/Backoff + Raw SHA-256"]
    end

    subgraph Lakehouse["3. Lakehouse Storage (MinIO S3 + DuckDB Warehouse)"]
        RAW["Raw Immutable Layer<br/>storage/raw_storage/ + MinIO raw/"]
        BRZ["Bronze Layer (Parquet ZSTD)<br/>bronze.delivery_*, pickup_*,<br/>roads, delivery_five_cities,<br/>ext_osm_places, ext_weather_*"]
        QG["Data Quality Gate<br/>Contracts + Schema Drift<br/>Quarantine (quarantine.*)"]
        SLV["Silver Layer (3 bảng)<br/>silver.delivery_tasks<br/>silver.pickup_tasks<br/>silver.unified_tasks"]
        GLD["Gold Layer (8 Analytics Marts)<br/>gold.time_trends, region_performance,<br/>courier_metrics, duration_buckets,<br/>duration_summary, pickup_sla,<br/>spatial_density_grid, mode_comparison"]
        META["Metadata & Audit<br/>meta.ingestion_runs, meta.schema_registry,<br/>meta.quality_runs, meta.schema_drift_events"]
    end

    subgraph Serving["4. Serving Layer (FastAPI :8080)"]
        API1["Logistics Analytics API<br/>/api/v1/logistics/* (BE-18..BE-25)"]
        API2["Data Quality & Drift API<br/>/api/v1/quality/*"]
        API3["Metadata & MinIO Inspection API<br/>/warehouse/tables, /query/preview, /query/stats, /schemas, /crawl/batches"]
    end

    S1 --> P1
    S2 --> P1
    S3 --> P2
    S4 --> P2

    P1 --> BRZ
    P1 --> META
    P2 --> RAW --> BRZ

    BRZ --> QG
    QG -->|Valid rows| SLV --> GLD
    QG -->|Invalid rows & Drift| META

    GLD --> API1
    META --> API2
    BRZ --> API3
    GLD --> API3
```

### 2.2. Thành phần hạ tầng Docker Compose

| Service | Container | Cổng | Vai trò |
|---|---|---|---|
| **MinIO** | `de-minio` | `9100` (S3 API)<br>`9101` (Console) | Lưu trữ Parquet theo tầng (`raw/`, `bronze/`, `silver/`, `gold/`), Schema JSON và làm DVC Remote |
| **Prefect 3 Server** | `de-prefect-server` | `4200` | Điều phối flow/task, lưu lịch sử run, quản lý 7 Deployments & lịch cron |
| **FastAPI Service** | `de-fastapi` | `8080` | Cổng Webhook kích hoạt Pipeline 1 & 2, 8 API phân tích `BE-18..BE-25`, API Quality/Drift và Fast Query SQL |
| **DuckDB Warehouse** | File cục bộ | `storage/warehouse.duckdb` | Cơ sở dữ liệu OLAP nhúng lưu toàn bộ bảng thật (`bronze`, `silver`, `gold`, `quarantine`, `meta`) |

### 2.3. Kiến trúc 6 tầng dữ liệu trong DuckDB & MinIO

| Tầng (Schema) | Mục đích | Bảng thực tế trong DuckDB |
|---|---|---|
| **Raw** (`raw_storage/` & MinIO `raw/`) | Lưu payload gốc bất biến kèm checksum `SHA-256` để audit và replay offline | `storage/raw_storage/pipeline_2/{source}/{batch_id}/` |
| **Bronze** (`bronze.*`) | Dữ liệu nguyên bản đã giải nén, chuẩn hóa tên cột & kiểu dữ liệu, lưu Parquet nén `ZSTD` | `delivery_{cq,hz,jl,sh,yt}`, `pickup_{cq,hz,jl,sh,yt}`, `roads`, `delivery_five_cities`, `ext_osm_places`, `ext_weather_hourly`, `ext_weather_daily` |
| **Quarantine** (`quarantine.*`) | Cách ly các bản ghi vi phạm Data Contract kèm lý do lỗi | `quarantine.delivery_sh`, `quarantine.pickup_sh`, ... |
| **Silver** (`silver.*`) | Làm sạch, chuẩn hóa timestamp, tính duration, đánh giá SLA, gán ô lưới không gian và hợp nhất 2 nghiệp vụ | `silver.delivery_tasks`, `silver.pickup_tasks`, `silver.unified_tasks` |
| **Gold** (`gold.*`) | **8 bảng tổng hợp sẵn (pre-aggregated marts)** tối ưu cho phản hồi API `< 15ms` | `gold.time_trends`, `gold.region_performance`, `gold.courier_metrics`, `gold.duration_buckets`, `gold.duration_summary`, `gold.pickup_sla`, `gold.spatial_density_grid`, `gold.mode_comparison` |
| **Meta** (`meta.*`) | Lưu vết vận hành, danh mục schema, lịch sử kiểm định chất lượng & sự kiện schema drift | `meta.ingestion_runs`, `meta.schema_registry`, `meta.quality_runs`, `meta.schema_drift_events` |

---

## 3. Hai luồng Pipeline, Xử lý dữ liệu & Data Quality

### 3.1. Pipeline 1 — Nạp dữ liệu LaDe Lossless & Schema Extractor
- **Giải nén thông minh theo magic-byte (`src/extractors/decompressor.py`):** Hỗ trợ `.zip`, `.gz`, `.xz`, `.tar.gz`, `.pkl.xz`, nhận diện định dạng nén bằng byte đầu file và chặn lỗ hổng **Zip-Slip** (path traversal).
- **Nhận diện định dạng thật (`src/extractors/file_detector.py`):** Tự động phân biệt CSV vs TSV (ví dụ `road-network/roads.csv` thực chất dùng tab delimiter và chứa cột `WKT` geometry), Parquet, JSON/JSONL, Pickle DataFrame.
- **Trích xuất Schema tự động (`src/extractors/schema_extractor.py`):** Gắn nhãn ngữ nghĩa (`WGS84_LAT`, `WGS84_LNG`, `WKT_GEOMETRY`, `MMDD_TIMESTAMP`, `IDENTIFIER`, `NUMERIC`, `CATEGORICAL`), tính tỷ lệ null, cardinality, min/max và lưu vào `meta.schema_registry` + MinIO `schemas/`.

### 3.2. Xử lý dữ liệu Medallion (`Bronze → Silver → Gold`)

Chi tiết công thức xử lý thực tế trong `src/transforms/silver_logistics.py` và `src/transforms/gold_logistics.py`:

| Hạng mục xử lý | Công thức / Quy tắc triển khai trong SQL DuckDB | Mục đích & Use Case |
|---|---|---|
| **Chuẩn hóa Timestamp** | `TRY_STRPTIME('{reference_year}-' \|\| col, '%Y-%m-%d %H:%M:%S')` (mặc định `reference_year = 2021`), tách `event_date`, `hour_of_day` (`0..23`), `day_of_week` (`ISODOW 1..7`) | Khôi phục mốc thời gian chuẩn từ chuỗi `MM-DD HH:MM:SS` của LaDe (`BE-18`) |
| **Khóa định danh chống trùng** | `region_key = task_type \|\| ':' \|\| city \|\| ':' \|\| region_id`<br>`courier_key = task_type \|\| ':' \|\| city \|\| ':' \|\| courier_id` | Tránh trùng ID khu vực/shipper giữa 5 thành phố và 2 nghiệp vụ (`BE-19`, `BE-20`) |
| **Thời gian xử lý (`duration_min`)** | `DATE_DIFF('second', accept_dt, finish_dt) / 60.0` | Đo thời gian hoàn thành đơn giao (`delivery_time`) và lấy (`pickup_time`) (`BE-21`, `BE-22`) |
| **Lọc ngoại lệ thời gian (`is_valid_duration`)** | `accept_dt IS NOT NULL AND finish_dt IS NOT NULL AND 0 < diff_sec <= 86400` (≤ 24 giờ) | Loại bỏ dữ liệu thời gian âm hoặc treo quá 24 giờ khỏi thống kê (`BE-21`, `BE-22`) |
| **Đánh giá SLA lấy hàng (`sla_status`)** | `UNKNOWN`: thiếu `finish_dt`/`tw_start_dt`/`tw_end_dt`<br>`EARLY`: `finish_dt < tw_start_dt`<br>`IN_WINDOW`: `tw_start_dt <= finish_dt <= tw_end_dt`<br>`LATE`: `finish_dt > tw_end_dt` | Đánh giá tuân thủ khung giờ hẹn lấy hàng, kèm `is_before_deadline` và `lateness_min` (`BE-23`) |
| **Kiểm tra tọa độ (`is_valid_coord`)** | Bounding box WGS84 riêng theo từng thành phố:<br>• Shanghai: `lng ∈ [120.8, 122.2], lat ∈ [30.6, 31.9]`<br>• Hangzhou: `lng ∈ [118.3, 121.0], lat ∈ [29.1, 30.7]`<br>• Chongqing: `lng ∈ [105.2, 110.3], lat ∈ [28.1, 32.3]`<br>• Jilin: `lng ∈ [125.5, 131.3], lat ∈ [42.0, 45.0]`<br>• Yantai: `lng ∈ [119.5, 122.0], lat ∈ [36.2, 38.5]` | Loại điểm GPS nhiễu ngoài phạm vi thành phố trước khi gom mật độ (`BE-24`) |
| **Lưới không gian (Spatial Grid)** | 2 độ phân giải:<br>• `grid_lat_005 / grid_lng_005 = ROUND(coord / 0.005) * 0.005` (`≈ 500m`)<br>• `grid_lat_001 / grid_lng_001 = ROUND(coord, 3)` (`≈ 100m`) | Gom cụm mật độ giao nhận để vẽ Heatmap/Hexbin tốc độ cao (`BE-24`) |

### 3.3. Data Quality Contracts, Schema Drift & Quarantine

Hệ thống hỗ trợ 6 loại luật kiểm định (`not_null`, `range`, `regex`, `accepted_values`, `unique`, `row_count_min`) với 2 mức độ nghiêm trọng (`error` — chặn/cách ly, `warn` — cảnh báo).

**3 bộ Data Contract mặc định (`src/quality/contracts.py`):**

| Contract | Áp dụng cho bảng | Cột bắt buộc (`required_columns`) | Luật kiểm định chính (`rules`) |
|---|---|---|---|
| `lade_delivery_contract` | `delivery_*` *(trừ `five_cities`)* | `order_id`, `city`, `courier_id`, `lng`, `lat`, `accept_time`, `delivery_time`, `ds` | • `row_count_min >= 10` (`error`)<br>• `order_id` not null (`error`)<br>• `accept_time`, `delivery_time` khớp regex `^\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}$` (`error`)<br>• `city ∈ {Shanghai, Hangzhou, Chongqing, Jilin, Yantai}` (`error`)<br>• `lng ∈ [105.0, 132.0]`, `lat ∈ [28.0, 45.5]` (`warn`) |
| `lade_pickup_contract` | `pickup_*` *(trừ `five_cities`)* | 8 cột trên + `pickup_time`, `time_window_start`, `time_window_end` | • Giống `delivery_*` và kiểm tra regex `MM-DD HH:MM:SS` cho cả `pickup_time`, `time_window_start`, `time_window_end` (`error`)<br>• Tọa độ WGS84 Trung Quốc (`warn`) |
| `lade_roads_contract` | `roads` | `osm_id`, `city`, `geometry` | • `row_count_min >= 1`, `osm_id` not null (`error`)<br>• `geometry` khớp regex WKT `^(LINESTRING\|MULTILINESTRING\|POLYGON\|POINT)\s*\(` (`error`) |

- **Quarantine (`quarantine.<table_name>`):** Mọi bản ghi vi phạm luật có `quarantine_bad_rows = True` được tách riêng kèm cột lý do vi phạm để audit/khắc phục mà không làm bẩn tầng Silver/Gold.
- **Phát hiện Schema Drift (`src/quality/schema_drift.py`):** Mỗi lần nạp/upload mới đều so sánh schema với bản gần nhất trong `meta.schema_registry`, tự động gắn cờ **Breaking Drift** (mất cột, đổi kiểu không tương thích) hoặc **Non-breaking Drift** (thêm cột mới) và lưu vào `meta.schema_drift_events`.

### 3.4. Pipeline 2 — Crawl External Public APIs (OpenStreetMap & Open-Meteo)

Pipeline 2 bổ sung dữ liệu ngữ cảnh bên ngoài (địa điểm/hạ tầng & thời tiết) với kiến trúc **Raw Immutable (SHA-256) → Bronze Parquet → DuckDB Idempotent UPSERT**, hỗ trợ **Failure Isolation** (lỗi ở OSM không làm gián đoạn Open-Meteo trong `crawl_all_external_flow`).

| Nguồn & File cấu hình | Bảng Bronze DuckDB | Khóa chính UPSERT (`primary_key`) | Đặc tả thu thập & chống lỗi |
|---|---|---|---|
| **OpenStreetMap Overpass**<br>`configs/sources/openstreetmap.yaml` | `bronze.ext_osm_places` | `["osm_type", "osm_id"]` | • 4 nhóm tag ưu tiên: `amenity`, `shop`, `highway` (`traffic_signals/crossing/bus_stop`), `building`<br>• **Grid Tiling** (`default_tile_deg = 0.12°`), hỗ trợ `sample` bbox và `full` bbox<br>• Xoay vòng **3 mirror Overpass**, retry `3` lần (`[2s, 5s, 10s]`), hỗ trợ `resume_batch_id` |
| **Open-Meteo Hourly**<br>`configs/sources/open_meteo.yaml` | `bronze.ext_weather_hourly` | `["city_code", "observed_at"]` | • 8 biến thời tiết theo giờ (`temperature_2m`, `relative_humidity_2m`, `precipitation`, `rain`, `snowfall`, `wind_speed_10m`, `cloud_cover`, `weather_code`)<br>• 2 chế độ: `archive` (mặc định `2023-05-01` → `2023-10-31`) và `forecast` (`past_days=2`, `forecast_days=7`) |
| **Open-Meteo Daily**<br>`configs/sources/open_meteo.yaml` | `bronze.ext_weather_daily` | `["city_code", "observed_date"]` | • 6 biến tổng hợp ngày (`temperature_2m_max/min`, `precipitation_sum`, `rain_sum`, `wind_speed_10m_max`, `weather_code`), kèm cột `mmdd` sẵn sàng join với LaDe |

---

## 4. Danh mục Use Case & API Phân tích

### 4.1. Nhóm C — 8 Use Case Phân tích Hoạt động Giao nhận (`BE-18` → `BE-25`)

| Mã UC | Tên Use Case | Mô tả nghiệp vụ | Gold Mart nguồn | FastAPI Endpoint | Tham số lọc thực tế |
|---|---|---|---|---|---|
| **BE-18** | Phân tích theo thời gian | Xu hướng khối lượng giao nhận theo ngày, theo giờ (`0–23h`), thứ trong tuần và giờ cao điểm (`peak_hour`) | `gold.time_trends` | `GET /api/v1/logistics/time-trend` | `city`, `task_type` (`all`/`delivery`/`pickup`), `date_from`, `date_to` |
| **BE-19** | Phân tích theo khu vực | So sánh sản lượng, số shipper, thời gian xử lý trung bình giữa các thành phố / khu vực (`region_id`) | `gold.region_performance` | `GET /api/v1/logistics/regions` | `city`, `task_type`, `top_regions` (`1..200`) |
| **BE-20** | Phân tích hoạt động shipper | Xếp hạng năng suất, số tác vụ, đơn/ngày hoạt động và thời gian xử lý của từng shipper | `gold.courier_metrics` | `GET /api/v1/logistics/couriers` | `city`, `task_type`, `sort_by` (`total_tasks`/`tasks_per_active_day`/`avg_duration_min`), `limit` |
| **BE-21** | Phân tích thời gian giao hàng | Phân phối (histogram buckets) & thống kê (`avg`, `median`, `p90`, `p95`) tác vụ giao hàng | `gold.duration_summary`<br>`gold.duration_buckets` | `GET /api/v1/logistics/delivery-duration` | `city`, `aoi_type` |
| **BE-22** | Phân tích thời gian lấy hàng | Phân phối (histogram buckets) & thống kê (`avg`, `median`, `p90`, `p95`) tác vụ lấy hàng | `gold.duration_summary`<br>`gold.duration_buckets` | `GET /api/v1/logistics/pickup-duration` | `city`, `aoi_type` |
| **BE-23** | Phân tích khung giờ lấy hàng (SLA) | Đánh giá tỷ lệ `EARLY`, `IN_WINDOW`, `LATE` và tỷ lệ hoàn thành trước hạn (`before_deadline_sla_pct`) | `gold.pickup_sla` | `GET /api/v1/logistics/pickup-sla` | `city`, `date_from`, `date_to`, `aoi_type` |
| **BE-24** | Phân tích phân bố không gian | Trực quan hóa mật độ giao nhận theo lưới tọa độ (`grid_lat`, `grid_lng`) để vẽ Heatmap/Hexbin | `gold.spatial_density_grid` | `GET /api/v1/logistics/spatial-density` | `city`, `task_type`, `min_tasks`, `limit` (`1..5000`) |
| **BE-25** | So sánh giao hàng & lấy hàng | Đối chiếu trực tiếp hai nghiệp vụ `delivery` vs `pickup` theo tổng thể và từng thành phố | `gold.mode_comparison` | `GET /api/v1/logistics/compare-modes` | `city` |

**Ví dụ cấu trúc JSON Response mẫu (phục vụ tích hợp Frontend / BI):**

`BE-18` (`GET /api/v1/logistics/time-trend?city=Shanghai`):
```json
{
  "use_case": "BE-18",
  "filters": { "city": "Shanghai", "task_type": "all", "date_from": null, "date_to": null },
  "peak_hour": 10,
  "daily": [{ "event_date": "2021-05-01", "task_count": 12450, "avg_duration_min": 42.3 }],
  "hourly": [{ "hour_of_day": 10, "task_count": 2180, "avg_duration_min": 38.7 }],
  "weekday": [{ "day_of_week": 1, "task_count": 18900, "avg_duration_min": 41.2 }],
  "duration_ms": 6.42
}
```

`BE-23` (`GET /api/v1/logistics/pickup-sla?city=Shanghai`):
```json
{
  "use_case": "BE-23",
  "filters": { "city": "Shanghai", "date_from": null, "date_to": null, "aoi_type": null },
  "overall": {
    "total_pickups": 98500,
    "early_pct": 14.2,
    "in_window_pct": 76.4,
    "late_pct": 9.4,
    "before_deadline_sla_pct": 90.6
  },
  "by_city": [{ "city": "Shanghai", "total_pickups": 98500, "before_deadline_sla_pct": 90.6 }],
  "by_hour": [{ "hour_of_day": 14, "total_pickups": 11200, "in_window_pct": 78.1, "late_pct": 8.5 }],
  "duration_ms": 5.18
}
```

### 4.2. Các Use Case Kỹ thuật Dữ liệu & Mở rộng (`DE-01` → `DE-04`)

| Mã UC | Use Case | Cách hệ thống đáp ứng | Endpoint / Công cụ |
|---|---|---|---|
| **DE-01** | Tiếp nhận file nén đa định dạng từ hệ thống ngoài | Upload `.zip`, `.gz`, `.xz`, `.pkl.xz`, `.csv`, `.tsv`, `.parquet` → tự giải nén, chuẩn hóa type, trích xuất schema và lưu MinIO + DuckDB | `POST /webhooks/sync/upload` |
| **DE-02** | Giám sát chất lượng dữ liệu & Schema Drift | Chạy kiểm định theo contract, cách ly dòng bẩn sang `quarantine.*`, phát hiện breaking schema drift giữa các đợt nạp | `/api/v1/quality/contracts`, `/check/{table}`, `/runs`, `/drift`, `/quarantine/{table}` |
| **DE-03** | Làm giàu dữ liệu giao nhận với Thời tiết & POI | Crawl thời tiết Open-Meteo (khớp theo `city_code` + `mmdd`) và địa điểm OSM Overpass để phân tích tác động thời tiết/hạ tầng lên SLA | `/webhooks/crawl/open-meteo`, `/webhooks/crawl/openstreetmap`, `/webhooks/crawl/replay` |
| **DE-04** | Khám phá Metadata, Preview Parquet & DuckDB UI cục bộ | Tra cứu danh mục bảng/schema, preview & thống kê Polars/NumPy từ MinIO qua API an toàn; truy vấn SQL nội bộ bằng DuckDB `READ_ONLY` + Built-in UI (`:4213`) | `GET /warehouse/tables`, `GET /query/{preview,stats}`, DuckDB CLI/UI |

---

## 5. Hướng dẫn cài đặt & sử dụng thực tế (Step-by-Step)

### 5.1. Khởi chạy Full Service bằng Docker Compose

```bash
cd dataengineer
cp .env.example .env
docker compose up -d --build
```

Kiểm tra trạng thái hệ thống:
```bash
docker compose ps
curl http://localhost:8080/health
```

**Giao diện quản trị:**
- **FastAPI Swagger UI (test trực tiếp mọi API):** http://localhost:8080/docs
- **Prefect 3 Dashboard:** http://localhost:4200
- **MinIO Console:** http://localhost:9101 (`minioadmin` / `minioadmin`)

*(Nếu chạy script Python cục bộ ngoài Docker:)*
```bash
cd dataengineer
poetry install
poetry run python lade_inspector.py
```

> **Lưu ý bảo mật Webhook:** Tất cả các endpoint `POST /webhooks/*` yêu cầu header `X-Webhook-Secret: dev-webhook-secret` (cấu hình trong `.env`).

### 5.2. Pipeline 1 — Sync LaDe & Upload file nén

```bash
# Sync 1 file đơn lẻ (tự nhận diện roads.csv là TSV + WKT geometry)
curl -X POST "http://localhost:8080/webhooks/sync" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"source_file": "road-network/roads.csv", "dataset_group": "lade/road_network", "limit_rows": 20000, "run_async": false}'

# Sync hàng loạt các nhóm LaDe vào MinIO + DuckDB + Schema Registry
curl -X POST "http://localhost:8080/webhooks/sync/lade" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"groups": ["delivery", "pickup", "road_network", "trajectory_pkl"], "limit_rows": 100000, "run_async": false}'

# Upload 1 file nén bất kỳ từ service bên ngoài (.zip, .gz, .xz, .tar.gz, .pkl.xz...)
curl -X POST "http://localhost:8080/webhooks/sync/upload" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -F "file=@LaDe/data_with_trajectory_20s/delivery_five_cities.pkl.xz" \
  -F "dataset_group=lade/trajectory" \
  -F "limit_rows=20000" \
  -F "run_async=false"

# Xem danh mục Schema đã tự động trích xuất
curl http://localhost:8080/schemas
curl http://localhost:8080/schemas/roads
```

### 5.3. Pipeline Medallion & 8 API Phân tích Giao nhận (`BE-18` → `BE-25`)

```bash
# 1. Xây dựng trọn gói Bronze -> Silver -> Gold (đặt limit_rows: null để chạy full 10.67M dòng)
curl -X POST "http://localhost:8080/webhooks/build-medallion" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"limit_rows": 100000, "run_bronze_sync": true, "upload_minio": true, "run_async": false}'

# 2. Gọi 8 API phân tích giao nhận đọc trực tiếp từ Gold Marts (< 15ms)
curl "http://localhost:8080/api/v1/logistics/time-trend?city=Shanghai&task_type=all"  # BE-18
curl "http://localhost:8080/api/v1/logistics/regions?top_regions=20"                 # BE-19
curl "http://localhost:8080/api/v1/logistics/couriers?city=Shanghai&limit=10"        # BE-20
curl "http://localhost:8080/api/v1/logistics/delivery-duration?city=Shanghai"        # BE-21
curl "http://localhost:8080/api/v1/logistics/pickup-duration?city=Shanghai"          # BE-22
curl "http://localhost:8080/api/v1/logistics/pickup-sla?city=Shanghai"               # BE-23
curl "http://localhost:8080/api/v1/logistics/spatial-density?city=Shanghai&limit=500" # BE-24
curl "http://localhost:8080/api/v1/logistics/compare-modes"                          # BE-25
```

### 5.4. Data Quality Contracts, Schema Drift & Quarantine

```bash
curl http://localhost:8080/api/v1/quality/contracts
curl -X POST "http://localhost:8080/api/v1/quality/check/delivery_sh?schema_name=bronze"
curl http://localhost:8080/api/v1/quality/runs
curl "http://localhost:8080/api/v1/quality/drift?breaking_only=true"
curl "http://localhost:8080/api/v1/quality/quarantine/delivery_sh?limit=20"
```

### 5.5. Pipeline 2 — Crawl Open-Meteo & OpenStreetMap

```bash
# Cách A: Chạy nhanh bằng CLI Python (không cần bật Docker/FastAPI)
cd dataengineer
poetry run python run_crawl.py --source open_meteo                 # Lưu JSON gốc + CSV preview
poetry run python run_crawl.py --source openstreetmap              # Crawl vùng mẫu Yantai
poetry run python run_crawl.py --source all                        # Chạy cả 2 nguồn
poetry run python run_crawl.py --source open_meteo --to-lakehouse  # Đẩy thẳng vào MinIO + DuckDB

# Cách B: Kích hoạt qua Webhook vào Lakehouse (Raw SHA-256 -> Bronze Parquet -> DuckDB Upsert)
curl -X POST "http://localhost:8080/webhooks/crawl/open-meteo" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"cities": ["jl", "yt", "sh", "hz", "cq"], "mode": "archive", "start_date": "2023-05-01", "end_date": "2023-10-31", "run_async": false}'

curl -X POST "http://localhost:8080/webhooks/crawl/open-meteo" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"cities": ["jl", "yt", "sh", "hz", "cq"], "mode": "forecast", "past_days": 2, "forecast_days": 7}'

curl -X POST "http://localhost:8080/webhooks/crawl/openstreetmap" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"cities": ["yt"], "mode": "sample", "run_async": false}'

# Xem lịch sử Raw Batch & Replay offline (không gọi lại API ngoài)
curl http://localhost:8080/crawl/batches
curl -X POST "http://localhost:8080/webhooks/crawl/replay" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"source_name": "open_meteo", "batch_id": "<BATCH_ID>"}'
```

### 5.6. Kiểm tra Warehouse, MinIO Parquet, DuckDB UI cục bộ & Chạy Test

```bash
# 1. Xem danh mục bảng trong DuckDB Warehouse (chỉ metadata, không mở raw SQL qua HTTP)
curl http://localhost:8080/warehouse/tables

# 2. Xem trước & thống kê file Parquet trên MinIO (Polars + NumPy)
curl http://localhost:8080/objects
curl "http://localhost:8080/query/preview?object_key=bronze/delivery_jl.parquet&limit=20"
curl "http://localhost:8080/query/stats?object_key=bronze/delivery_jl.parquet&column=lng"

# 3. Mở DuckDB Built-in Web UI cục bộ (chỉ đọc, không xung đột với FastAPI)
cd dataengineer
poetry run python -c "import duckdb, time; con=duckdb.connect(); con.execute(\"ATTACH 'storage/warehouse.duckdb' AS warehouse (READ_ONLY)\"); print(con.execute('CALL start_ui()').fetchall()); time.sleep(3600)"
# -> Mở trình duyệt tại http://localhost:4213

# 4. Chạy toàn bộ bộ kiểm thử tự động
cd dataengineer && poetry run pytest -v

# 5. Dừng & dọn dẹp Docker services
docker compose down          # Dừng container, giữ nguyên dữ liệu MinIO/Prefect/DuckDB
docker compose down -v       # Dừng và xóa sạch Docker volumes (MinIO + Prefect DB)
```

---

## 6. Đồng bộ đa máy (MinIO + DuckDB + DVC + Prefect)

Toàn bộ 3 tầng trạng thái của `dataengineer/` được đồng bộ chuẩn hóa khi phát triển trên nhiều máy:
1. **Prefect Deployments:** Deployment-as-Code qua `prefect.yaml` + Git.
2. **MinIO Object Storage & Git Commit Versioning:** qua `DVC`.
3. **DuckDB Warehouse (`storage/warehouse.duckdb`):** qua `CHECKPOINT` + Snapshot / Rebuild / DVC.

### 6.1. Cấu hình Remote MinIO dùng chung (làm 1 lần duy nhất)
Endpoint MinIO phải truy cập được từ cả 2 máy (chọn 1 trong 3: **Tailscale IP**, **VPS/NAS**, hoặc **Cloudflare R2 / S3**):
```bash
cd dataengineer
# Lưu endpoint chung vào .dvc/config (commit lên Git)
poetry run dvc remote modify minio endpointurl http://<SHARED_MINIO_HOST>:9100

# Lưu credentials cục bộ trên TỪNG máy vào .dvc/config.local (KHÔNG commit lên Git)
poetry run dvc remote modify --local minio access_key_id minioadmin
poetry run dvc remote modify --local minio secret_access_key minioadmin
```

### 6.2. Quy trình chuẩn trên Máy A (Đẩy lên sau khi làm xong)
Script tự động chạy `CHECKPOINT` xả WAL trước khi đóng gói để tránh hỏng file `.duckdb`:
```bash
cd dataengineer

# Cách A — Gắn chặt warehouse.duckdb với Git commit bằng DVC (khuyến nghị)
./scripts/sync_duckdb.sh dvc-push
git add storage/warehouse.duckdb.dvc storage/.gitignore .dvc/config prefect.yaml
git commit -m "data: sync warehouse.duckdb & prefect deployments"
git push

# Cách B — Đẩy nhanh snapshot trực tiếp lên MinIO (không cần tạo commit DVC)
./scripts/sync_duckdb.sh push
# Hoặc chạy qua Docker (không cần Poetry trên host):
docker compose --profile sync run --rm duckdb-sync push
```

### 6.3. Quy trình chuẩn trên Máy B (Kéo toàn bộ về máy mới)
```bash
git pull
cd dataengineer
poetry install
docker compose up -d --build

# Kéo dữ liệu thật từ MinIO khớp chính xác với Git commit hiện tại
./scripts/sync_duckdb.sh dvc-pull
# (Hoặc nếu Máy A đẩy bằng Cách B snapshot: ./scripts/sync_duckdb.sh pull)

# Đồng bộ toàn bộ 7 Prefect Deployments & lịch chạy từ prefect.yaml
poetry run prefect deploy --all
# (Hoặc trong Docker: docker compose exec fastapi prefect deploy --all)
```

### 6.4. Bảng tra cứu nhanh các chế độ Sync

| Thành phần | Chế độ | Lệnh thực hiện | Khi nào dùng |
|---|---|---|---|
| **Prefect Deployments** | Deployment-as-Code | `poetry run prefect deploy --all` | Luôn dùng sau `git pull` (không sync `prefect.db`) |
| **DuckDB + Git Commit** | DVC Push / Pull | `./scripts/sync_duckdb.sh dvc-push`<br>`./scripts/sync_duckdb.sh dvc-pull` | Gắn phiên bản dữ liệu với đúng commit Git |
| **DuckDB Quay về commit cũ** | DVC Checkout | `git checkout <hash> && poetry run dvc checkout` | Rollback dữ liệu về trạng thái của commit trước |
| **DuckDB Snapshot nhanh** | MinIO Push / Pull | `./scripts/sync_duckdb.sh push`<br>`./scripts/sync_duckdb.sh pull` | 1 người đổi qua lại giữa 2 máy nhanh (có `CHECKPOINT` + atomic swap) |
| **DuckDB Đa máy không xung đột** | Rebuild từ Parquet | `./scripts/sync_duckdb.sh rebuild`<br>hoặc `POST /warehouse/sync/rebuild` | Nhiều máy cùng nạp các bảng khác nhau lên MinIO |
| **Sync qua FastAPI** | HTTP Webhook | `POST /warehouse/sync/{push,pull,rebuild}` (header `X-Webhook-Secret`) | Kích hoạt đồng bộ tự động từ CI/CD hoặc bên ngoài |

---

## 7. Runbook Vận hành & Xử lý sự cố (Troubleshooting)

| Sự cố / Triệu chứng | Nguyên nhân | Cách khắc phục chuẩn |
|---|---|---|
| **Overpass API trả `429 Too Many Requests`, timeout hoặc HTML error** | Public Overpass mirror bị giới hạn tốc độ khi crawl vùng rộng | Hệ thống tự xoay vòng 3 mirror & retry 3 lần. Nếu batch dừng giữa chừng, gọi lại `/webhooks/crawl/openstreetmap` kèm `"resume_batch_id": "<BATCH_ID>"` để chạy tiếp các tile chưa xong; nếu đã có raw JSON, dùng `POST /webhooks/crawl/replay` để parse lại offline. |
| **DuckDB báo lỗi `Conflicting lock` khi chạy song song** | DuckDB chỉ cho phép 1 writer kết nối cùng lúc vào `storage/warehouse.duckdb` | Chạy các pipeline ghi tuần tự (`"run_async": false`) hoặc điều phối qua Prefect work pool concurrency = 1. Nếu nhiều máy nạp độc lập, đẩy Parquet lên MinIO rồi chạy `POST /warehouse/sync/rebuild`. |
| **Prefect Server lỗi Alembic migration (`Can't locate revision ...`)** | Volume SQLite cũ (`de_prefect_data`) khác phiên bản Prefect vừa nâng/hạ cấp | Xóa riêng volume Prefect rồi khởi động lại:<br>`docker compose down && docker volume rm dataengineer_de_prefect_data && docker compose up -d && poetry run prefect deploy --all` |
| **Hết RAM (OOM) khi chạy Medallion toàn bộ 10.67 triệu dòng LaDe** | Container Docker giới hạn bộ nhớ mặc định thấp | Dùng `"limit_rows": 100000` khi phát triển/demo. Khi chạy full (`"limit_rows": null`), cấp tối thiểu **4–8 GB RAM** cho Docker Desktop và chạy riêng từng nhóm `groups: ["delivery"]` rồi `["pickup"]`. |
| **Webhook trả về `401 Unauthorized`** | Thiếu hoặc sai header bảo mật | Bổ sung header `-H "X-Webhook-Secret: dev-webhook-secret"` khớp biến `WEBHOOK_SECRET` trong `.env`. |

---

## 8. Phụ lục: Toàn bộ 32 API Endpoints & 7 Prefect Deployments

### 8.1. Toàn bộ 32 FastAPI Endpoints

> **Chính sách bảo mật:** Các endpoint nhận raw SQL (`POST /warehouse/sql`, `POST /query/sql`) đã được gỡ bỏ khỏi HTTP API để phòng chống SQL/LFI/DoS. Client bên ngoài chỉ truy cập dữ liệu qua các Typed Endpoints (`BE-18..BE-25`) hoặc metadata read-only.

| Nhóm | Method & Path | Chức năng |
|---|---|---|
| **Health & Storage** | `GET /health`, `GET /objects` | Kiểm tra kết nối MinIO/Prefect/DuckDB, liệt kê object trên MinIO |
| **Query Inspection** | `GET /query/preview`, `GET /query/stats` | Xem trước & thống kê số nhanh trên Parquet MinIO bằng Polars + NumPy |
| **DuckDB Warehouse** | `GET /warehouse/tables`, `POST /warehouse/sync/{push,pull,rebuild}` | Liệt kê danh mục bảng & đồng bộ snapshot DuckDB ↔ MinIO |
| **Pipeline 1 Webhooks** | `POST /webhooks/ingest`, `POST /webhooks/sync`, `POST /webhooks/sync/upload`, `POST /webhooks/sync/lade`, `POST /webhooks/build-medallion` | Nạp file nén/LaDe và kích hoạt pipeline `Bronze → Silver → Gold` |
| **Schema Registry** | `GET /schemas`, `GET /schemas/{table_name}` | Tra cứu schema ngữ nghĩa tự động trích xuất theo từng bảng |
| **Logistics (`BE-18..25`)** | `GET /api/v1/logistics/{time-trend,regions,couriers,delivery-duration,pickup-duration,pickup-sla,spatial-density,compare-modes}` | 8 API phân tích giao nhận đọc từ 8 Gold Marts |
| **Data Quality & Drift** | `GET /api/v1/quality/contracts`, `POST /api/v1/quality/check/{table_name}`, `GET /api/v1/quality/runs`, `GET /api/v1/quality/drift`, `GET /api/v1/quality/quarantine/{table_name}` | Kiểm định contract, giám sát schema drift, tra cứu dòng lỗi |
| **Pipeline 2 Crawlers** | `POST /webhooks/crawl/openstreetmap`, `POST /webhooks/crawl/open-meteo`, `POST /webhooks/crawl/replay`, `GET /crawl/batches` | Crawl dữ liệu công khai, replay batch offline, xem manifest SHA-256 |

### 8.2. Toàn bộ 7 Prefect 3.8.8 Deployments (`prefect.yaml`)

| Deployment Name | Flow Entrypoint | Mục đích |
|---|---|---|
| `lade-ingest-delivery-jl` | `src/flows/lade_pipeline.py:ingest_lade_to_minio_flow` | Nạp mẫu `delivery_jl.csv` (có lịch cron 02:00) |
| `lade-ingest-roads` | `src/flows/lade_pipeline.py:ingest_lade_to_minio_flow` | Nạp mạng lưới đường `roads.csv` (TSV + WKT) |
| `lade-sync-batch` | `src/flows/sync_pipeline.py:sync_lade_batch_flow` | Sync hàng loạt các nhóm LaDe sang Bronze + Schema Registry |
| `lade-logistics-medallion` | `src/flows/medallion_pipeline.py:build_logistics_medallion_flow` | Chạy trọn gói `Bronze → Silver → Gold` cho `BE-18..BE-25` |
| `external-crawl-openstreetmap-sample` | `src/flows/external_pipeline.py:crawl_openstreetmap_flow` | Crawl POI/hạ tầng OpenStreetMap mẫu |
| `external-crawl-open-meteo-archive` | `src/flows/external_pipeline.py:crawl_open_meteo_flow` | Crawl thời tiết lịch sử 5 thành phố LaDe |
| `external-crawl-open-meteo-daily-forecast` | `src/flows/external_pipeline.py:crawl_open_meteo_flow` | Crawl dự báo thời tiết định kỳ hàng ngày (cron 01:00) |
