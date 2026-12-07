-- ============================================================================
-- 01_schemas.sql — 4 Core Schemas per docs/dataengineer-docs.md (§9)
-- Compatible with PostgreSQL 15/16+ and DuckDB 1.0/2.0+
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS source_lade;
CREATE SCHEMA IF NOT EXISTS source_external;
CREATE SCHEMA IF NOT EXISTS metadata;
