# Pipeverse Data Engineer — Chạy Full Service

Tài liệu duy nhất để khởi chạy và sử dụng toàn bộ stack Data Engineering trong thư mục `dataengineer/`.

> **Cần sơ đồ kiến trúc hệ thống, phân rã chức năng & Use Case?** Xem tại [ARCHITECTURE.md](./ARCHITECTURE.md).
>
> **Cần báo cáo tổng thể All-in-One (kiến trúc, công thức xử lý, Quality, API, hướng dẫn sử dụng & Runbook)?** Xem tại [REPORT.md](./REPORT.md).
>
> **Cần đồng bộ dữ liệu, DuckDB, MinIO & Prefect sang máy dev khác?** Xem hướng dẫn chuẩn tại [SYNC.md](./SYNC.md).

---

## 1. Kiến trúc Full Service

| Service | Container | Cổng | Vai trò |
|---|---|---|---|
| **MinIO** | `de-minio` | `9100` (API) / `9101` (Console) | Object Storage S3 lưu Parquet (`bronze/`, `silver/`, `gold/`) & DVC remote |
| **Prefect 3 Server** | `de-prefect-server` | `4200` | Điều phối pipeline (`lade-ingest-to-minio`), quản lý deployments & lịch chạy |
| **FastAPI** | `de-fastapi` | `8080` | Cổng Webhook nạp dữ liệu + Fast Query API (DuckDB / Polars / NumPy) |
| **DuckDB Warehouse** | File cục bộ | `storage/warehouse.duckdb` | Lưu bảng dữ liệu thật (`bronze`, `silver`, `gold`, `meta.ingestion_runs`) |

---

## 2. Khởi chạy Full Service bằng Docker

```bash
cd dataengineer
cp .env.example .env
docker compose up -d --build
```

Kiểm tra trạng thái toàn bộ dịch vụ:
```bash
docker compose ps
curl http://localhost:8080/health
```

- **FastAPI Swagger UI:** http://localhost:8080/docs
- **Prefect 3 UI:** http://localhost:4200
- **MinIO Console:** http://localhost:9101 (`minioadmin` / `minioadmin`)

*(Nếu chạy script Python cục bộ ngoài Docker:)*
```bash
cd dataengineer
poetry install
poetry run python lade_inspector.py
```

---

## 3. Sử dụng Webhook & Fast Query API

### 3.1. Gọi Webhook Upload file nén / không nén từ Service bên ngoài (giải nén + chuẩn hóa type + extract schema)
Hỗ trợ `.zip`, `.gz`, `.xz`, `.tar.gz`, `.pkl.xz`, `.csv`, `.tsv`, `.parquet`, `.json`, `.jsonl`:
```bash
curl -X POST "http://localhost:8080/webhooks/sync/upload" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -F "file=@LaDe/data_with_trajectory_20s/delivery_five_cities.pkl.xz" \
  -F "dataset_group=lade/trajectory" \
  -F "limit_rows=20000" \
  -F "run_async=false"
```

### 3.2. Gọi Webhook Sync file hoặc nhóm dữ liệu trong `LaDe/` → MinIO + DuckDB + Schema Registry
```bash
# Sync 1 file (tự nhận diện roads.csv là TSV + WKT geometry)
curl -X POST "http://localhost:8080/webhooks/sync" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{
    "source_file": "road-network/roads.csv",
    "dataset_group": "lade/road_network",
    "limit_rows": 20000,
    "run_async": false
  }'

# Hoặc sync hàng loạt theo nhóm (delivery, pickup, five_cities, road_network, trajectory_pkl)
curl -X POST "http://localhost:8080/webhooks/sync/lade" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"groups": ["delivery", "road_network", "trajectory_pkl"], "limit_rows": 20000, "run_async": true}'

# Xem danh mục Schema đã trích xuất theo type
curl http://localhost:8080/schemas
curl http://localhost:8080/schemas/roads
```

### 3.2b. Pipeline 2 — Crawl External Public APIs (OpenStreetMap Overpass & Open-Meteo)
Cấu hình nguồn nằm tại `configs/sources/openstreetmap.yaml` và `configs/sources/open_meteo.yaml`.

**Test nhanh 1 lệnh duy nhất bằng Python (không cần bật Docker/FastAPI):**
```bash
cd dataengineer
python run_crawl.py --source open_meteo            # Test nhanh Open-Meteo (lưu JSON gốc + xuất CSV xem trước)
python run_crawl.py --source openstreetmap         # Test nhanh OpenStreetMap (vùng mẫu Yantai)
python run_crawl.py --source all                   # Chạy cả 2 nguồn
python run_crawl.py --source open_meteo --to-lakehouse  # Đẩy luôn vào MinIO + DuckDB (khi chạy trong Poetry/Docker)
```

**Hoặc kích hoạt qua FastAPI Webhook (đẩy đầy đủ vào MinIO + DuckDB):**
Dữ liệu gốc được lưu bất biến kèm SHA-256 tại `storage/raw_storage/pipeline_2/` (+ MinIO `raw/external/`), sau đó parse thành Bronze Parquet và **UPSERT chống trùng** vào DuckDB (`bronze.ext_osm_places`, `bronze.ext_weather_hourly`, `bronze.ext_weather_daily`):
```bash
# 1. Crawl thời tiết lịch sử (Archive) cho 5 thành phố LaDe từ Open-Meteo
curl -X POST "http://localhost:8080/webhooks/crawl/open-meteo" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{
    "cities": ["jl", "yt", "sh", "hz", "cq"],
    "mode": "archive",
    "start_date": "2023-05-01",
    "end_date": "2023-10-31",
    "run_async": false
  }'

# 2. Crawl thời tiết gần đây + dự báo (Forecast - chạy định kỳ hàng ngày)
curl -X POST "http://localhost:8080/webhooks/crawl/open-meteo" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"cities": ["jl", "yt", "sh", "hz", "cq"], "mode": "forecast", "past_days": 2, "forecast_days": 7}'

# 3. Crawl địa điểm & hạ tầng đô thị từ OpenStreetMap Overpass API (sample bbox MVP)
curl -X POST "http://localhost:8080/webhooks/crawl/openstreetmap" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"cities": ["yt"], "mode": "sample", "run_async": false}'

# 4. Xem lịch sử các Raw Batch (batch_id, status, SHA-256 checksums)
curl "http://localhost:8080/crawl/batches"

# 5. Replay một batch có sẵn từ Raw Storage (không gọi lại API bên ngoài)
curl -X POST "http://localhost:8080/webhooks/crawl/replay" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"source_name": "open_meteo", "batch_id": "open_meteo_20261208_100000"}'
```

### 3.3. Chạy Pipeline Medallion & 8 API Phân tích Giao nhận (`BE-13` → `BE-20`)
```bash
# Kích hoạt toàn bộ Bronze -> Silver -> Gold (mặc định 100,000 dòng/file cho 10 file TP; đặt null để chạy full 10.67M)
curl -X POST "http://localhost:8080/webhooks/build-medallion" \
  -H "Content-Type: application/json" \
  -H "X-Webhook-Secret: dev-webhook-secret" \
  -d '{"limit_rows": 100000, "run_bronze_sync": true, "upload_minio": true, "run_async": false}'

# 8 Endpoints BE-13..BE-20 đọc trực tiếp từ Gold Marts (< 15ms)
curl "http://localhost:8080/api/v1/logistics/time-trend?city=Shanghai"          # BE-13
curl "http://localhost:8080/api/v1/logistics/regions"                           # BE-14
curl "http://localhost:8080/api/v1/logistics/couriers?limit=10"                 # BE-15
curl "http://localhost:8080/api/v1/logistics/delivery-duration"                 # BE-16
curl "http://localhost:8080/api/v1/logistics/pickup-duration"                   # BE-17
curl "http://localhost:8080/api/v1/logistics/pickup-sla"                        # BE-18
curl "http://localhost:8080/api/v1/logistics/spatial-density?city=Shanghai"     # BE-19
curl "http://localhost:8080/api/v1/logistics/compare-modes"                     # BE-20
```

### 3.4. Data Quality Contracts, Schema Drift & Quarantine (`/api/v1/quality/*`)
```bash
# Xem danh sách Data Contracts đang áp dụng
curl http://localhost:8080/api/v1/quality/contracts

# Chạy kiểm định chất lượng & cách ly dòng lỗi cho 1 bảng Bronze
curl -X POST "http://localhost:8080/api/v1/quality/check/delivery_sh?schema_name=bronze"

# Xem lịch sử Quality Gate, Schema Drift và các dòng bị cách ly (quarantine)
curl http://localhost:8080/api/v1/quality/runs
curl "http://localhost:8080/api/v1/quality/drift?breaking_only=true"
curl "http://localhost:8080/api/v1/quality/quarantine/delivery_sh?limit=20"
```

### 3.5. Query nhanh trực tiếp trên DuckDB Warehouse (khuyến nghị)
```bash
# Liệt kê các bảng đang có trong storage/warehouse.duckdb
curl http://localhost:8080/warehouse/tables

# Chạy SQL read-only trực tiếp
curl -X POST "http://localhost:8080/warehouse/sql" \
  -H "Content-Type: application/json" \
  -d '{
    "sql": "SELECT city, COUNT(*) AS orders FROM bronze.delivery_jl GROUP BY city"
  }'
```

### 3.6. Query trực tiếp file Parquet trên MinIO
```bash
# Liệt kê file Parquet trên MinIO
curl http://localhost:8080/objects

# Xem trước 20 dòng đầu bằng Polars
curl "http://localhost:8080/query/preview?object_key=bronze/delivery_jl.parquet&limit=20"

# Thống kê nhanh bằng Polars + NumPy
curl "http://localhost:8080/query/stats?object_key=bronze/delivery_jl.parquet&column=lng"

# Chạy DuckDB SQL trên 1 file Parquet cụ thể từ MinIO
curl -X POST "http://localhost:8080/query/sql" \
  -H "Content-Type: application/json" \
  -d '{
    "object_key": "bronze/delivery_jl.parquet",
    "sql": "SELECT COUNT(*) AS total FROM data"
  }'
```

---

## 4. Dừng & Dọn dẹp Service

```bash
cd dataengineer
docker compose down          # Dừng container, giữ nguyên dữ liệu MinIO/Prefect/DuckDB
docker compose down -v       # Dừng và xóa sạch Docker volumes (MinIO + Prefect DB)
```
