-- ============================================================================
-- 04_metadata_tables.sql — Batch Management, Logs & Quarantine
-- Aligned with docs/dataengineer-docs.md (§9), Phase 1 MD (C3) & Backend PDF
-- ============================================================================

CREATE TABLE IF NOT EXISTS metadata.data_sources (
    source_name VARCHAR PRIMARY KEY,
    pipeline_id VARCHAR NOT NULL,
    source_type VARCHAR NOT NULL,
    description VARCHAR,
    registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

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
    ingested_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS metadata.ingestion_logs (
    log_id VARCHAR PRIMARY KEY,
    batch_id VARCHAR NOT NULL,
    stage VARCHAR NOT NULL,
    level VARCHAR NOT NULL,
    message VARCHAR NOT NULL,
    logged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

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
    quarantined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
