-- ============================================================================
-- 05_staging_tables.sql — Ephemeral Staging Mirrors for Transactional Upsert
-- ============================================================================

CREATE TABLE IF NOT EXISTS staging.stg_delivery_data AS
SELECT * FROM source_lade.delivery_data WHERE 1 = 0;

CREATE TABLE IF NOT EXISTS staging.stg_pickup_data AS
SELECT * FROM source_lade.pickup_data WHERE 1 = 0;

CREATE TABLE IF NOT EXISTS staging.stg_road_network AS
SELECT * FROM source_lade.road_network WHERE 1 = 0;

CREATE TABLE IF NOT EXISTS staging.stg_courier_trajectory AS
SELECT * FROM source_lade.courier_trajectory WHERE 1 = 0;

CREATE TABLE IF NOT EXISTS staging.stg_geographic_data AS
SELECT * FROM source_external.geographic_data WHERE 1 = 0;

CREATE TABLE IF NOT EXISTS staging.stg_weather_data AS
SELECT * FROM source_external.weather_data WHERE 1 = 0;
