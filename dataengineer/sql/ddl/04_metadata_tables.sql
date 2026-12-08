-- Mục đích: Khởi tạo 4 bảng quản trị hệ thống thuộc schema `metadata` (AC-07, AC-10)

-- 1. Danh mục các nguồn dữ liệu đã đăng ký vào hệ thống
CREATE TABLE IF NOT EXISTS metadata.data_sources (
    source_name VARCHAR PRIMARY KEY,
    pipeline_id VARCHAR NOT NULL,
    source_type VARCHAR NOT NULL,
    description VARCHAR,
    registered_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 2. Sổ cái quản lý từng lô dữ liệu (Batch), mã kiểm toàn vẹn SHA-256 và trạng thái vòng đời
CREATE TABLE IF NOT EXISTS metadata.ingestion_batches (
    batch_id VARCHAR PRIMARY KEY,
    pipeline_id VARCHAR NOT NULL,
    source_name VARCHAR NOT NULL,
    dataset_group VARCHAR NOT NULL,
    raw_path VARCHAR NOT NULL,
    checksum_sha256 VARCHAR NOT NULL,
    record_count BIGINT NOT NULL,
    status VARCHAR NOT NULL,
    error_message VARCHAR,
    ingested_at TIMESTAMPTZ NOT NULL
);

-- 3. Nhật ký sự kiện chi tiết theo từng chặng xử lý của mỗi Batch
CREATE TABLE IF NOT EXISTS metadata.ingestion_logs (
    log_id VARCHAR PRIMARY KEY,
    batch_id VARCHAR NOT NULL,
    stage VARCHAR NOT NULL,
    level VARCHAR NOT NULL,
    message VARCHAR NOT NULL,
    logged_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- 4. Kho lưu vết các bản ghi bị cách ly (Quarantine) kèm quy tắc vi phạm và lý do cụ thể
CREATE TABLE IF NOT EXISTS metadata.quarantine_records (
    quarantine_id VARCHAR PRIMARY KEY,
    batch_id VARCHAR NOT NULL,
    table_name VARCHAR NOT NULL,
    record_key VARCHAR,
    city_std VARCHAR,
    lng DOUBLE PRECISION,
    lat DOUBLE PRECISION,
    rule_violated VARCHAR NOT NULL,
    reason VARCHAR NOT NULL,
    raw_payload_json VARCHAR,
    quarantined_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);
