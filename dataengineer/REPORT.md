# Báo Cáo Kiến Trúc, Chức Năng, Use Case & Hướng Dẫn Sử Dụng — Pipeverse Data Engineer

Tài liệu báo cáo tổng thể cho hệ thống **Pipeverse Data Engineer** (`dataengineer/`), tổng hợp đầy đủ **kiến trúc Lakehouse Medallion**, **2 luồng Pipeline dữ liệu** (LaDe Logistics & External Public APIs), **hệ thống kiểm định chất lượng / Schema Drift / Quarantine**, **bộ Use Case phân tích giao nhận `BE-13` → `BE-20`** và **hướng dẫn vận hành, sử dụng thực tế**.

---

## 1. Tổng quan hệ thống (Executive Summary)

Hệ thống `dataengineer/` được thiết kế theo mô hình **Modern Data Lakehouse (Medallion Architecture)** gọn nhẹ, chạy hoàn toàn cục bộ qua Docker Compose và đồng bộ được giữa nhiều máy dev bằng Git + DVC + MinIO.

| Hạng mục | Thông số hiện tại |
|---|---|
| **Ngôn ngữ & Quản lý gói** | Python `3.12`, Poetry (`pyproject.toml` + `poetry.lock`) |
| **Data Processing & OLAP** | Polars `2.2.0`, DuckDB `2.0.1`, NumPy, Pandas `3.1.2` |
| **Object Storage & Versioning** | MinIO (S3-compatible) + DVC `3.67.1` (`storage/warehouse.duckdb.dvc`) |
| **Orchestration** | Prefect `3.8.8` (**7 Deployments** trong `prefect.yaml`) |
| **Serving & Webhook API** | FastAPI `0.149.0` (**34 Endpoints** chia làm 5 nhóm) |
| **Data Pipelines** | **Pipeline 1:** LaDe Logistics (`Raw → Bronze → Silver → Gold` + Quality/Drift/Quarantine)<br>**Pipeline 2:** External Crawlers (OpenStreetMap Overpass & Open-Meteo Archive/Forecast) |
| **Kiểm thử tự động** | **16/16 pytest tests PASS** (Extractors, Medallion BE-13..20, Quality/Drift, External Crawlers) |

---

## 2. Kiến trúc hệ thống (Architecture)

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
        BRZ["Bronze Layer (Parquet ZSTD)<br/>bronze.delivery_*, pickup_*,<br/>roads, trajectory, ext_osm_*, ext_weather_*"]
        QG["Data Quality Gate<br/>Contracts + Schema Drift<br/>Quarantine (quarantine.*)"]
        SLV["Silver Layer (Cleaned)<br/>silver.logistics_events<br/>(Duration, SLA, Rollover, Grid)"]
        GLD["Gold Layer (7 Analytics Marts)<br/>gold.mart_time_trend, mart_region_summary,<br/>mart_courier_performance, mart_duration_stats,<br/>mart_pickup_sla, mart_spatial_grid, mart_mode_comparison"]
        META["Metadata & Audit<br/>meta.ingestion_runs, meta.schema_registry,<br/>meta.quality_runs, meta.schema_drift_events"]
    end

    subgraph Serving["4. Serving Layer (FastAPI :8080)"]
        API1["Logistics Analytics API<br/>/api/v1/logistics/* (BE-13..BE-20)"]
        API2["Data Quality & Drift API<br/>/api/v1/quality/*"]
        API3["Warehouse & MinIO Query API<br/>/warehouse/sql, /query/sql, /schemas, /crawl/batches"]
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
| **Prefect 3 Server** | `de-prefect-server` | `4200` | Điều phối flow/task, lưu lịch sử run, quản lý 7 Deployments & cron schedules |
| **FastAPI Service** | `de-fastapi` | `8080` | Cổng Webhook kích hoạt Pipeline 1 & 2, API phân tích `BE-13..BE-20`, API Quality/Drift và Fast Query SQL |
| **DuckDB Warehouse** | File cục bộ | `storage/warehouse.duckdb` | Cơ sở dữ liệu OLAP nhúng, lưu toàn bộ bảng thật (`bronze`, `silver`, `gold`, `quarantine`, `meta`) |

### 2.3. Kiến trúc các tầng dữ liệu (Medallion + Governance)

| Tầng (Schema) | Mục đích | Bảng tiêu biểu trong DuckDB |
|---|---|---|
| **Raw** (`raw_storage/` & MinIO `raw/`) | Lưu payload JSON/file gốc bất biến kèm checksum `SHA-256` để audit và replay offline | `storage/raw_storage/pipeline_2/{source}/{batch_id}/` |
| **Bronze** (`bronze.*`) | Dữ liệu nguyên bản đã giải nén, chuẩn hóa tên cột & kiểu dữ liệu, lưu Parquet nén `ZSTD` | `delivery_{cq,hz,jl,sh,yt}`, `pickup_{cq,hz,jl,sh,yt}`, `roads`, `delivery_five_cities`, `ext_osm_places`, `ext_weather_hourly`, `ext_weather_daily` |
| **Quarantine** (`quarantine.*`) | Cách ly các bản ghi vi phạm Data Contract (thiếu trường bắt buộc, tọa độ ngoài phạm vi, thời gian âm...) | `quarantine.delivery_sh`, `quarantine.pickup_sh`, ... |
| **Silver** (`silver.*`) | Hợp nhất `delivery` & `pickup`, chuẩn hóa timestamp `MM-DD HH:MM:SS` (xử lý rollover qua 00:00), tính `duration_min`, `sla_met`, gán ô lưới không gian | `silver.logistics_events` |
| **Gold** (`gold.*`) | 7 bảng tổng hợp sẵn (pre-aggregated marts) tối ưu cho phản hồi API `< 15ms` | `gold.mart_time_trend`, `gold.mart_region_summary`, `gold.mart_courier_performance`, `gold.mart_duration_stats`, `gold.mart_pickup_sla`, `gold.mart_spatial_grid`, `gold.mart_mode_comparison` |
| **Meta** (`meta.*`) | Lưu vết vận hành, danh mục schema, lịch sử kiểm định chất lượng & phát hiện schema drift | `meta.ingestion_runs`, `meta.schema_registry`, `meta.quality_runs`, `meta.schema_drift_events` |

---

## 3. Danh mục chức năng chính (Core Features)

### 3.1. Pipeline 1 — Nạp dữ liệu LaDe Lossless & Schema Extractor
- **Giải nén thông minh theo magic-byte (`src/extractors/decompressor.py`):** Hỗ trợ `.zip`, `.gz`, `.xz`, `.tar.gz`, `.pkl.xz`, tự động phát hiện file nén không phụ thuộc đuôi file và chặn lỗ hổng **Zip-Slip** (path traversal).
- **Nhận diện định dạng thật (`src/extractors/file_detector.py`):** Tự động phân biệt CSV vs TSV (ví dụ `road-network/roads.csv` thực chất dùng tab delimiter và chứa cột `WKT` geometry), Parquet, JSON/JSONL, Pickle DataFrame.
- **Trích xuất Schema tự động (`src/extractors/schema_extractor.py`):** Tự động gắn nhãn ngữ nghĩa cột (`WGS84_LAT`, `WGS84_LNG`, `WKT_GEOMETRY`, `MMDD_TIMESTAMP`, `IDENTIFIER`, `NUMERIC`, `CATEGORICAL`), tính tỷ lệ null, cardinality, min/max và lưu vào `meta.schema_registry` + MinIO `schemas/`.

### 3.2. Pipeline 1 — Medallion Logistics (`Bronze → Silver → Gold`)
- **Xử lý nghiệp vụ giao nhận (`src/transforms/silver_logistics.py`):**
  - Hợp nhất toàn bộ 5 thành phố (Chongqing, Hangzhou, Jilin, Shanghai, Yantai) và 2 nghiệp vụ (`delivery`, `pickup`).
  - Xử lý định dạng thời gian không có năm (`MM-DD HH:MM:SS`) và tự động cộng `+1 ngày` nếu phát hiện rollover qua nửa đêm.
  - Tính thời gian xử lý thực tế (`duration_min`), đánh giá đáp ứng khung giờ lấy hàng (`pickup_sla_status`: `early` / `on_time` / `late`), và tạo tọa độ lưới không gian (`grid_lat`, `grid_lng`) để vẽ heatmap mật độ.
- **Tạo 7 Gold Marts (`src/transforms/gold_logistics.py`):** Tính sẵn các chỉ số tổng hợp (`count`, `avg`, `median`, `p90`, `p95`, `sla_rate`) giúp 8 endpoint `BE-13..BE-20` trả dữ liệu tức thì.

### 3.3. Data Quality Contracts, Schema Drift & Quarantine
- **Data Quality Contracts (`src/quality/contracts.py` & `engine.py`):** Định nghĩa luật kiểm định theo từng loại bảng (kiểu dữ liệu, cột bắt buộc `not_null`, dải giá trị hợp lệ `lat/lng`, quy tắc thời gian). Dòng hợp lệ đi tiếp vào Silver/Gold; dòng lỗi được tách sang `quarantine.<table_name>` kèm cột `_quarantine_reason`.
- **Phát hiện Schema Drift (`src/quality/schema_drift.py`):** So sánh schema giữa phiên bản mới upload và phiên bản đã đăng ký trước đó trong `meta.schema_registry`:
  - **Breaking Drift:** Mất cột, đổi kiểu dữ liệu không tương thích.
  - **Non-breaking Drift:** Thêm cột mới, thay đổi độ phân bổ/nullability nhẹ.
  - Ghi toàn bộ sự kiện vào `meta.schema_drift_events` để cảnh báo.

### 3.4. Pipeline 2 — Crawl External Public APIs (OpenStreetMap & Open-Meteo)
- **Open-Meteo Weather Collector (`src/crawlers/open_meteo.py`):**
  - Chế độ `archive`: Lấy dữ liệu thời tiết lịch sử theo giờ & theo ngày (nhiệt độ, độ ẩm, lượng mưa, sức gió, `weather_code`) khớp với giai đoạn tháng 5–10 của 5 thành phố LaDe.
  - Chế độ `forecast`: Chạy định kỳ hàng ngày lấy dữ liệu gần đây + dự báo 7 ngày.
- **OpenStreetMap Overpass Collector (`src/crawlers/openstreetmap.py`):**
  - Tự động chia lưới bbox (**Grid Tiling**) cho vùng lớn, xoay vòng nhiều mirror Overpass khi gặp lỗi `429/5xx`, có retry + exponential backoff và hỗ trợ `resume_batch_id` tiếp tục các ô chưa xong.
- **Raw Immutable Storage & Replay (`src/crawlers/base.py`, `src/flows/external_pipeline.py`):**
  - Lưu nguyên bản JSON kèm manifest + `SHA-256` tại `storage/raw_storage/pipeline_2/`.
  - Cho phép **Replay offline** (`POST /webhooks/crawl/replay`) để parse lại và nạp lại mà không gọi lại API ngoài.
  - **UPSERT chống trùng (Idempotent)** vào DuckDB (`bronze.ext_osm_places`, `bronze.ext_weather_hourly`, `bronze.ext_weather_daily`).

### 3.5. Đồng bộ đa máy (Multi-Machine Sync)
- Đồng bộ file dữ liệu thật `storage/warehouse.duckdb` qua **DVC + MinIO** gắn trực tiếp với Git commit (`storage/warehouse.duckdb.dvc`).
- Đồng bộ cấu hình pipeline qua `prefect.yaml` (xem chi tiết tại [SYNC.md](./SYNC.md)).

---

## 4. Danh mục Use Case & Ánh xạ triển khai

### 4.1. Nhóm C — 8 Use Case Phân tích Hoạt động Giao nhận (`BE-13` → `BE-20`)

| Mã UC | Tên Use Case | Mô tả nghiệp vụ | Gold Mart nguồn | FastAPI Endpoint | Tham số lọc chính |
|---|---|---|---|---|---|
| **BE-13** | Phân tích theo thời gian | Xu hướng khối lượng giao nhận theo ngày (`MM-DD`) và theo giờ (`0–23h`) | `gold.mart_time_trend` | `GET /api/v1/logistics/time-trend` | `city`, `mode` (`delivery`/`pickup`), `granularity` (`day`/`hour`) |
| **BE-14** | Phân tích theo khu vực | So sánh sản lượng, số shipper, thời gian xử lý trung bình giữa các thành phố / khu vực (`region_id`) | `gold.mart_region_summary` | `GET /api/v1/logistics/regions` | `city`, `mode`, `limit` |
| **BE-15** | Phân tích hoạt động shipper | Xếp hạng năng suất, số lượng tác vụ và thời gian xử lý trung bình/trung vị của từng `courier_id` | `gold.mart_courier_performance` | `GET /api/v1/logistics/couriers` | `city`, `mode`, `sort_by`, `limit` |
| **BE-16** | Phân tích thời gian giao hàng | Phân phối & thống kê thời gian xử lý tác vụ giao hàng (`avg`, `median`, `p90`, `p95`, histogram buckets) | `gold.mart_duration_stats` | `GET /api/v1/logistics/delivery-duration` | `city`, `region_id` |
| **BE-17** | Phân tích thời gian lấy hàng | Phân phối & thống kê thời gian xử lý tác vụ lấy hàng (`avg`, `median`, `p90`, `p95`) | `gold.mart_duration_stats` | `GET /api/v1/logistics/pickup-duration` | `city`, `region_id` |
| **BE-18** | Phân tích khung giờ lấy hàng (SLA) | Đánh giá tỷ lệ lấy hàng đúng hạn (`on_time`), sớm (`early`) và trễ (`late`) so với khung giờ hẹn | `gold.mart_pickup_sla` | `GET /api/v1/logistics/pickup-sla` | `city`, `region_id` |
| **BE-19** | Phân tích phân bố không gian | Trực quan hóa mật độ điểm giao/nhận theo lưới tọa độ (`grid_lat`, `grid_lng`) để vẽ Heatmap/Hexbin | `gold.mart_spatial_grid` | `GET /api/v1/logistics/spatial-density` | `city`, `mode`, `limit` |
| **BE-20** | So sánh giao hàng & lấy hàng | Đối chiếu trực tiếp hai nghiệp vụ `delivery` vs `pickup` về sản lượng, thời gian xử lý, số shipper và độ phủ | `gold.mart_mode_comparison` | `GET /api/v1/logistics/compare-modes` | `city` |

### 4.2. Các Use Case Kỹ thuật Dữ liệu & Mở rộng (DE Platform Use Cases)

| Mã UC | Use Case | Cách hệ thống đáp ứng | Endpoint / Công cụ |
|---|---|---|---|
| **DE-01** | Tiếp nhận file nén đa định dạng từ hệ thống ngoài | Upload `.zip`, `.gz`, `.xz`, `.pkl.xz`, `.csv`, `.tsv`, `.parquet` → tự giải nén, chuẩn hóa type, trích xuất schema và lưu MinIO + DuckDB | `POST /webhooks/sync/upload` |
| **DE-02** | Giám sát chất lượng dữ liệu & Schema Drift | Chạy kiểm định theo contract, cách ly dòng bẩn sang `quarantine.*`, phát hiện breaking schema drift giữa các đợt nạp | `/api/v1/quality/contracts`, `/check/{table}`, `/runs`, `/drift`, `/quarantine/{table}` |
| **DE-03** | Làm giàu dữ liệu giao nhận với Thời tiết & POI | Crawl thời tiết Open-Meteo (khớp theo `city_code` + `mmdd`) và địa điểm OSM Overpass để phân tích tác động thời tiết/hạ tầng lên SLA giao nhận | `/webhooks/crawl/open-meteo`, `/webhooks/crawl/openstreetmap`, `/webhooks/crawl/replay` |
| **DE-04** | Truy vấn phân tích Ad-hoc tốc độ cao | Chạy SQL read-only trực tiếp trên DuckDB Warehouse hoặc đọc Parquet trực tiếp trên MinIO bằng Polars | `POST /warehouse/sql`, `POST /query/sql`, `GET /query/stats` |

---

## 5. Hướng dẫn cài đặt & sử dụng thực tế (How to Use)

### Bước 1: Khởi chạy toàn bộ dịch vụ (Docker Compose)

```bash
cd dataengineer
cp .env.example .env
docker compose up -d --build
```

Kiểm tra hệ thống đã sẵn sàng:
```bash
docker compose ps
curl http://localhost:8080/health
```

**Giao diện quản trị:**
- **FastAPI Swagger UI (test trực tiếp mọi API):** http://localhost:8080/docs
- **Prefect 3 Dashboard:** http://localhost:4200
- **MinIO Console:** http://localhost:9101 (tài khoản mặc định `minioadmin` / `minioadmin`)

> **Lưu ý bảo mật Webhook:** Tất cả các endpoint `POST /webhooks/*` yêu cầu header `X-Webhook-Secret: dev-webhook-secret` (cấu hình trong `.env`).

---

### Bước 2: Sử dụng Pipeline 1 — Sync LaDe & Upload file nén

**Cách A — Sync hàng loạt dữ liệu LaDe có sẵn vào MinIO + DuckDB + Schema Registry:**
```bash
curl -X POST "http://localhost:8080/webhooks/sync/lade" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"groups": ["delivery", "pickup", "road_network", "trajectory_pkl"], "limit_rows": 100000, "run_async": false}'
```

**Cách B — Đẩy 1 file nén bất kỳ từ service bên ngoài:**
```bash
curl -X POST "http://localhost:8080/webhooks/sync/upload" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -F "file=@LaDe/data_with_trajectory_20s/delivery_five_cities.pkl.xz" \
  -F "dataset_group=lade/trajectory" \
  -F "limit_rows=20000" \
  -F "run_async=false"
```

**Xem danh mục Schema đã tự động trích xuất:**
```bash
curl http://localhost:8080/schemas
curl http://localhost:8080/schemas/roads
```

---

### Bước 3: Chạy Pipeline Medallion & Sử dụng 8 Use Case `BE-13` → `BE-20`

**1. Kích hoạt xây dựng toàn bộ `Bronze → Silver → Gold`:**
```bash
curl -X POST "http://localhost:8080/webhooks/build-medallion" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"limit_rows": 100000, "run_bronze_sync": true, "upload_minio": true, "run_async": false}'
```
*(Đặt `"limit_rows": null` nếu muốn xử lý toàn bộ 10.67 triệu dòng của LaDe.)*

**2. Gọi 8 API phục vụ trực tiếp báo cáo & dashboard (`BE-13` → `BE-20`):**
```bash
# BE-13: Xu hướng giao nhận theo thời gian (ngày/giờ)
curl "http://localhost:8080/api/v1/logistics/time-trend?city=Shanghai&granularity=hour"

# BE-14: So sánh hoạt động giữa các khu vực
curl "http://localhost:8080/api/v1/logistics/regions?limit=20"

# BE-15: Thống kê năng suất & thời gian xử lý của shipper
curl "http://localhost:8080/api/v1/logistics/couriers?city=Shanghai&limit=10"

# BE-16: Phân tích thời gian giao hàng (Delivery)
curl "http://localhost:8080/api/v1/logistics/delivery-duration?city=Shanghai"

# BE-17: Phân tích thời gian lấy hàng (Pickup)
curl "http://localhost:8080/api/v1/logistics/pickup-duration?city=Shanghai"

# BE-18: Đánh giá SLA khung giờ lấy hàng
curl "http://localhost:8080/api/v1/logistics/pickup-sla?city=Shanghai"

# BE-19: Phân bố mật độ không gian (Heatmap)
curl "http://localhost:8080/api/v1/logistics/spatial-density?city=Shanghai&limit=500"

# BE-20: So sánh nghiệp vụ Giao hàng vs Lấy hàng
curl "http://localhost:8080/api/v1/logistics/compare-modes"
```

---

### Bước 4: Sử dụng Data Quality Contracts, Schema Drift & Quarantine

```bash
# 1. Xem danh sách Data Contracts đang áp dụng
curl http://localhost:8080/api/v1/quality/contracts

# 2. Chạy kiểm định chất lượng & cách ly dòng lỗi cho 1 bảng
curl -X POST "http://localhost:8080/api/v1/quality/check/delivery_sh?schema_name=bronze"

# 3. Xem lịch sử các lần chạy Quality Gate
curl http://localhost:8080/api/v1/quality/runs

# 4. Lọc các sự kiện Schema Drift nghiêm trọng (breaking)
curl "http://localhost:8080/api/v1/quality/drift?breaking_only=true"

# 5. Xem chi tiết các bản ghi bị cách ly (kèm lý do lỗi)
curl "http://localhost:8080/api/v1/quality/quarantine/delivery_sh?limit=20"
```

---

### Bước 5: Sử dụng Pipeline 2 — Crawl Open-Meteo & OpenStreetMap

**Cách A — Chạy nhanh bằng CLI Python (không cần bật Docker):**
```bash
cd dataengineer
poetry run python run_crawl.py --source open_meteo            # Crawl thời tiết + xuất CSV preview
poetry run python run_crawl.py --source openstreetmap         # Crawl vùng mẫu Yantai
poetry run python run_crawl.py --source open_meteo --to-lakehouse  # Đẩy thẳng vào MinIO + DuckDB
```

**Cách B — Gọi Webhook đầy đủ vào Lakehouse (Raw SHA-256 → Bronze Parquet → DuckDB Upsert):**
```bash
# 1. Crawl thời tiết lịch sử 5 thành phố LaDe (Archive)
curl -X POST "http://localhost:8080/webhooks/crawl/open-meteo" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"cities": ["jl", "yt", "sh", "hz", "cq"], "mode": "archive", "start_date": "2023-05-01", "end_date": "2023-10-31", "run_async": false}'

# 2. Crawl POI & hạ tầng đô thị OpenStreetMap (Sample MVP)
curl -X POST "http://localhost:8080/webhooks/crawl/openstreetmap" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"cities": ["yt"], "mode": "sample", "run_async": false}'

# 3. Xem danh sách Raw Batch kèm SHA-256 & trạng thái
curl http://localhost:8080/crawl/batches

# 4. Replay lại 1 batch từ Raw Storage (không gọi lại API ngoài)
curl -X POST "http://localhost:8080/webhooks/crawl/replay" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"source_name": "open_meteo", "batch_id": "<BATCH_ID>"}'
```

---

### Bước 6: Truy vấn SQL trực tiếp & Chạy kiểm thử tự động

```bash
# Liệt kê tất cả bảng trong DuckDB Warehouse
curl http://localhost:8080/warehouse/tables

# Chạy SQL read-only trực tiếp (ví dụ kết hợp dữ liệu giao hàng với thời tiết)
curl -X POST "http://localhost:8080/warehouse/sql" \
  -H "Content-Type: application/json" \
  -d '{"sql": "SELECT city, mode, total_orders, avg_duration_min FROM gold.mart_mode_comparison"}'

# Chạy toàn bộ bộ kiểm thử tự động (16 tests)
cd dataengineer && poetry run pytest -v
```

---

## 6. Danh mục toàn bộ API & Prefect Deployments

### 6.1. Toàn bộ 34 FastAPI Endpoints

| Nhóm | Method & Path | Chức năng |
|---|---|---|
| **Health & Storage** | `GET /health`, `GET /objects` | Kiểm tra kết nối MinIO/Prefect/DuckDB, liệt kê object trên MinIO |
| **Query Engine** | `GET /query/preview`, `POST /query/sql`, `GET /query/stats` | Đọc nhanh Parquet trên MinIO bằng Polars + NumPy |
| **DuckDB Warehouse** | `GET /warehouse/tables`, `POST /warehouse/sql`, `POST /warehouse/sync/{push,pull,rebuild}` | Truy vấn OLAP trực tiếp & đồng bộ snapshot DuckDB ↔ MinIO |
| **Pipeline 1 Webhooks** | `POST /webhooks/ingest`, `POST /webhooks/sync`, `POST /webhooks/sync/upload`, `POST /webhooks/sync/lade`, `POST /webhooks/build-medallion` | Nạp file nén/LaDe và kích hoạt pipeline `Bronze → Silver → Gold` |
| **Schema Registry** | `GET /schemas`, `GET /schemas/{table_name}` | Tra cứu schema ngữ nghĩa tự động trích xuất theo từng bảng |
| **Logistics (`BE-13..20`)** | `GET /api/v1/logistics/{time-trend,regions,couriers,delivery-duration,pickup-duration,pickup-sla,spatial-density,compare-modes}` | 8 API phân tích giao nhận đọc từ Gold Marts |
| **Data Quality & Drift** | `GET /api/v1/quality/contracts`, `POST /api/v1/quality/check/{table_name}`, `GET /api/v1/quality/runs`, `GET /api/v1/quality/drift`, `GET /api/v1/quality/quarantine/{table_name}` | Kiểm định contract, giám sát schema drift, tra cứu dòng lỗi |
| **Pipeline 2 Crawlers** | `POST /webhooks/crawl/openstreetmap`, `POST /webhooks/crawl/open-meteo`, `POST /webhooks/crawl/replay`, `GET /crawl/batches` | Crawl dữ liệu công khai, replay batch offline, xem manifest SHA-256 |

### 6.2. Toàn bộ 7 Prefect 3.8.8 Deployments (`prefect.yaml`)

| Deployment Name | Flow Entrypoint | Mục đích |
|---|---|---|
| `lade-ingest-delivery-jl` | `src/flows/lade_pipeline.py:ingest_lade_to_minio_flow` | Nạp mẫu `delivery_jl.csv` (có lịch cron 02:00) |
| `lade-ingest-roads` | `src/flows/lade_pipeline.py:ingest_lade_to_minio_flow` | Nạp mạng lưới đường `roads.csv` (TSV + WKT) |
| `lade-sync-batch` | `src/flows/sync_pipeline.py:sync_lade_batch_flow` | Sync hàng loạt các nhóm LaDe sang Bronze + Schema Registry |
| `lade-logistics-medallion` | `src/flows/medallion_pipeline.py:build_logistics_medallion_flow` | Chạy trọn gói `Bronze → Silver → Gold` cho `BE-13..BE-20` |
| `external-crawl-openstreetmap-sample` | `src/flows/external_pipeline.py:crawl_openstreetmap_flow` | Crawl POI/hạ tầng OpenStreetMap mẫu |
| `external-crawl-open-meteo-archive` | `src/flows/external_pipeline.py:crawl_open_meteo_flow` | Crawl thời tiết lịch sử 5 thành phố LaDe |
| `external-crawl-open-meteo-daily-forecast` | `src/flows/external_pipeline.py:crawl_open_meteo_flow` | Crawl dự báo thời tiết định kỳ hàng ngày (cron 01:00) |

---

## 7. Tài liệu liên quan

- **Hướng dẫn chạy nhanh dịch vụ:** [README.md](./README.md)
- **Hướng dẫn đồng bộ dữ liệu đa máy (MinIO + DuckDB + DVC + Prefect):** [SYNC.md](./SYNC.md)
