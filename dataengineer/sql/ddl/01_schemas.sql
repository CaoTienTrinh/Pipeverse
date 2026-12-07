-- Mục đích: Khởi tạo đúng 4 schema chuẩn của Data Warehouse (tương thích PostgreSQL 16+ và DuckDB)
-- 1. staging         : Bảng tạm trung gian phục vụ nạp chống trùng lặp (Transactional Upsert)
-- 2. source_lade     : Dữ liệu sạch từ Pipeline 1 (LaDe Delivery, Pickup, Road Network, Trajectory)
-- 3. source_external : Dữ liệu sạch từ Pipeline 2 (OpenStreetMap Overpass API, Open-Meteo Weather)
-- 4. metadata        : Quản lý danh mục nguồn, vòng đời Batch, nhật ký chạy và bản ghi cách ly (Quarantine)

CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS source_lade;
CREATE SCHEMA IF NOT EXISTS source_external;
CREATE SCHEMA IF NOT EXISTS metadata;
