# Data Engineering Module — Multi-Source Logistics Pipeline & Analytics (`LaDe`)

Hệ thống tiếp nhận, kiểm định chất lượng, lưu trữ Data Warehouse và trích xuất đặc trưng trên bộ dữ liệu **Cainiao-AI/LaDe** kết hợp nguồn dữ liệu mở (**OpenStreetMap Overpass API** & **Open-Meteo Historical Weather API**).

## 1. Kiến trúc & Quy chuẩn Dữ liệu

- **Pipeline 1 (`pipeline_1_lade/`)**: Tiếp nhận theo lô dữ liệu LaDe chuẩn (loại bỏ 3 tệp cắt mẫu dư thừa ở gốc), kiểm kê streaming `manifest.csv` + `raw.sha256`, kiểm chứng khóa `K1`–`K6`.
- **Pipeline 2 (`pipeline_2_external/`)**: Tiếp nhận độc lập từ OpenStreetMap Overpass API, Open-Meteo Archive API, Web Crawler (tuân thủ `robots.txt`) và File Importer (CSV/JSON/Parquet). Cô lập lỗi hoàn toàn với Pipeline 1 (`AC-09`).
- **Raw Storage (`raw_storage/`)**: Lưu nguyên bản gốc bất biến trong `original/` kèm `metadata.json` (`checksum_sha256`) và bản gương `bronze.parquet` gắn metadata truy vết.
- **Processing (`processing/` & `quality/`)**:
  - `cleaning/`: Chuẩn hóa chuỗi, xử lý thiếu tôn trọng cột `nullable_by_design`, lọc sai kiểu số, khử trùng theo khóa ghép và đối soát dòng tuyệt đối (`input == cleaned + rejected + duplicates`).
  - `transformation/`: Ánh xạ `city_std` (`K5`), lưu song song chuỗi thời gian gốc và `TIMESTAMP` gắn năm tham chiếu `2022`, nội suy tọa độ GPS theo dòng thời gian Shipper (`<= 30 phút`), quy đổi `EPSG:3857 <-> WGS84` và ước lượng tốc độ đường theo `fclass`.
  - `validation/` & `quarantine`: Cổng kiểm định tách riêng bản ghi lỗi sang `data/quarantine/` và bảng `metadata.dq_result` (phục vụ `UC2`), chặn nạp batch nếu tỷ lệ lỗi nghiêm trọng vượt ngưỡng cấu hình.
- **Warehouse & Gold Layer (`warehouse/`, `sql/`)**: Hỗ trợ song song **PostgreSQL 16** (qua SQLAlchemy) và **DuckDB** (`< 512MB RAM`) với cùng bộ DDL 5 schema (`staging`, `source_lade`, `source_external`, `metadata`, `gold_analytics`), nạp Upsert Idempotent (`AC-14`) và dựng sẵn bảng Gold cho `UC1`–`UC8` cùng truy vết `lineage_edge`.
- **Data Selection (`selection/`)**: Xuất 3 chế độ dữ liệu ra `data/selected/` (Chỉ Pipeline 1 + 3 bảng đặc trưng ML `feat_eta_task` *Point-in-Time*, `feat_route_day`, `feat_region_series`; Chỉ Pipeline 2; Kết hợp LaDe + OSM & LaDe + Weather).

## 2. Lệnh Chạy Nhanh (One-Command CLI)

```powershell
# 1. Kiểm kê Manifest, SHA-256 và kiểm chứng khóa K1-K6 (CRISP-ML(Q) Gate B)
$env:PYTHONPATH="dataengineer/src"
.\.venv\Scripts\python.exe -m dataengineer.pipeline_1_lade.inspect_files --config dataengineer/configs/contract.yaml --sample

# 2. Chạy toàn bộ Pipeline 1 + Pipeline 2 -> Warehouse -> Gold -> Selection (Chế độ Sample nhẹ RAM)
.\.venv\Scripts\python.exe -m dataengineer.processing.runner --config dataengineer/configs/contract.yaml --sample

# 3. Chạy kiểm thử nghiệm thu tự động Pytest (AC-01 -> AC-14)
.\.venv\Scripts\python.exe -m pytest dataengineer/tests -v
```
