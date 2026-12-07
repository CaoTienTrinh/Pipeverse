-- ============================================================================
-- 03_external_tables.sql — Pipeline 2 (OpenStreetMap, Weather, External Imports)
-- ============================================================================

CREATE TABLE IF NOT EXISTS source_external.geographic_data (
    osm_type VARCHAR NOT NULL,
    osm_id BIGINT NOT NULL,
    city_std VARCHAR NOT NULL,
    lat DOUBLE PRECISION NOT NULL,
    lng DOUBLE PRECISION NOT NULL,
    place_name VARCHAR,
    category VARCHAR NOT NULL,
    subcategory VARCHAR,
    batch_id VARCHAR NOT NULL,
    source_name VARCHAR NOT NULL,
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (osm_type, osm_id)
);

CREATE TABLE IF NOT EXISTS source_external.weather_data (
    city_std VARCHAR NOT NULL,
    obs_time TIMESTAMP NOT NULL,
    ds VARCHAR NOT NULL,
    obs_hour INTEGER NOT NULL,
    temperature_c DOUBLE PRECISION NOT NULL,
    humidity_pct DOUBLE PRECISION,
    precipitation_mm DOUBLE PRECISION NOT NULL,
    wind_speed_kmh DOUBLE PRECISION,
    is_rainy BOOLEAN NOT NULL,
    batch_id VARCHAR NOT NULL,
    source_name VARCHAR NOT NULL,
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (city_std, obs_time)
);

CREATE TABLE IF NOT EXISTS source_external.external_delivery_data (
    external_record_id VARCHAR PRIMARY KEY,
    source_name VARCHAR NOT NULL,
    city_std VARCHAR,
    lat DOUBLE PRECISION,
    lng DOUBLE PRECISION,
    payload_json VARCHAR,
    batch_id VARCHAR NOT NULL,
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
