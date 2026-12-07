-- ============================================================================
-- 04_metadata_tables.sql — Batch Management, Data Quality, Pipeline Runs & Lineage
-- Serves Backend Processing History + Notion Use Cases UC2, UC6, UC7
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

CREATE TABLE IF NOT EXISTS metadata.dq_result (
    dq_id VARCHAR PRIMARY KEY,
    run_id VARCHAR NOT NULL,
    batch_id VARCHAR NOT NULL,
    table_name VARCHAR NOT NULL,
    rule_name VARCHAR NOT NULL,
    rows_checked BIGINT NOT NULL,
    rows_failed BIGINT NOT NULL,
    fail_rate DOUBLE PRECISION NOT NULL,
    checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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

CREATE TABLE IF NOT EXISTS metadata.pipeline_run (
    run_id VARCHAR PRIMARY KEY,
    pipeline_name VARCHAR NOT NULL,
    batch_id VARCHAR NOT NULL,
    params_json VARCHAR,
    status VARCHAR NOT NULL,
    rows_in BIGINT NOT NULL,
    rows_out BIGINT NOT NULL,
    rows_quarantined BIGINT NOT NULL,
    started_at TIMESTAMP NOT NULL,
    finished_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS metadata.lineage_edge (
    edge_id VARCHAR PRIMARY KEY,
    run_id VARCHAR NOT NULL,
    batch_id VARCHAR NOT NULL,
    source_table VARCHAR NOT NULL,
    target_table VARCHAR NOT NULL,
    transformation VARCHAR NOT NULL,
    rows_in BIGINT NOT NULL,
    rows_out BIGINT NOT NULL,
    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
