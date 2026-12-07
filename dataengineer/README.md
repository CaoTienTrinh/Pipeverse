# Data Engineering — Multi-Source Data Ingestion & Warehouse (`LaDe`)

Hệ thống tiếp nhận dữ liệu đa nguồn, kiểm định chất lượng, lưu trữ tập trung trong Data Warehouse và trích xuất dữ liệu phục vụ Data Mining & Backend API (tuân thủ `docs/dataengineer-docs.md` và khung kiểm toán `CRISP-ML(Q) §3.1`).

## 1. Kiến trúc 7 Hạng mục Cốt lõi

1. **Pipeline 1 (`pipeline_1_lade/`)**: Tiếp nhận bộ dữ liệu `Cainiao-AI/LaDe` có sẵn (loại bỏ 3 tệp cắt mẫu ở gốc), kiểm kê streaming `manifest.csv` + `raw.sha256` và kiểm chứng khóa `K1`–`K6`.
2. **Pipeline 2 (`pipeline_2_external/`)**: Tiếp nhận dữ liệu mở bên ngoài từ **OpenStreetMap Overpass API**, **Open-Meteo Weather API**, Web Crawler (`robots.txt`) và File Importer (CSV, JSON, Parquet). Cô lập lỗi độc lập với Pipeline 1 (`AC-09`).
3. **Raw Data Storage (`raw_storage/`)**: Lưu trữ bản gốc bất biến trong `original/`, dữ liệu trích xuất trong `extracted/records.parquet` và `metadata.json` (`checksum_sha256`) theo từng `batch_id` (`AC-04`, `AC-10`).
4. **Data Cleaning (`processing/cleaning/`)**: Chuẩn hóa chuỗi, xử lý thiếu tôn trọng các trường `nullable_by_design`, phát hiện sai kiểu số, khử trùng theo khóa ghép và đối soát dòng tuyệt đối (`input == cleaned + rejected + duplicates`, `AC-05`).
5. **Data Transformation (`processing/transformation/`)**: Ánh xạ schema theo YAML, chuẩn hóa `city_std` (`K5`), lưu song song chuỗi thời gian gốc và `TIMESTAMP` tham chiếu `2022`, quy đổi tọa độ `EPSG:3857 <-> WGS84` và ước lượng tốc độ đường theo `fclass` (`AC-06`).
6. **Data Validation & Quarantine (`processing/validation/`, `quality/`)**: Phân tách lỗi bản ghi đẩy vào `data/quarantine/` kèm lý do với lỗi cấp Batch vượt ngưỡng cấu hình (`AC-07`).
7. **Data Warehouse & Data Selection (`warehouse/`, `selection/`, `sql/`)**: Nạp Transactional Upsert Idempotent (`AC-08`, `AC-14`) vào 4 schema chuẩn (`staging`, `source_lade`, `source_external`, `metadata` — tương thích đồng thời PostgreSQL 16 và DuckDB `< 512MB RAM`), hỗ trợ xuất 3 trường hợp dữ liệu ra `data/selected/` (Chỉ Pipeline 1, Chỉ Pipeline 2, hoặc Kết hợp LaDe + OSM / Weather — `AC-11`, `AC-12`).

## 2. Lệnh Chạy Nhanh (One-Command CLI)

```powershell
$env:PYTHONPATH="dataengineer/src"

# 1. Kiểm kê Manifest, SHA-256 và kiểm chứng khóa K1-K6
.\.venv\Scripts\python.exe -m dataengineer.pipeline_1_lade.inspect_files --config dataengineer/configs/contract.yaml --sample

# 2. Chạy toàn bộ Pipeline 1 + Pipeline 2 -> Cleaning -> Transform -> Validate -> Warehouse -> Selection
.\.venv\Scripts\python.exe -m dataengineer.processing.runner --config dataengineer/configs/contract.yaml --sample

# 3. Chạy kiểm thử tự động Pytest (AC-01 -> AC-14)
.\.venv\Scripts\python.exe -m pytest dataengineer/tests -v
```
