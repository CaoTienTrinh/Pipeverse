-- ============================================================================
-- 01_schemas.sql — Logical Schema Separation (DE + Backend Shared PostgreSQL)
-- Compatible with PostgreSQL 15/16+ and DuckDB 1.0/2.0+
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS source_lade;
CREATE SCHEMA IF NOT EXISTS source_external;
CREATE SCHEMA IF NOT EXISTS metadata;
CREATE SCHEMA IF NOT EXISTS gold_analytics;
