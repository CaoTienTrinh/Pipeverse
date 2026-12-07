-- ============================================================================
-- 02_lade_tables.sql — Pipeline 1 (LaDe Core, Dimensions, and Gold Analytics)
-- Rules enforced: K1 composite keys (city_std, order_id); K2 isolated trajectory
-- ============================================================================

CREATE TABLE IF NOT EXISTS source_lade.delivery_data (
    city_std VARCHAR NOT NULL,
    order_id VARCHAR NOT NULL,
    region_id BIGINT NOT NULL,
    courier_id BIGINT NOT NULL,
    aoi_id BIGINT NOT NULL,
    aoi_type BIGINT NOT NULL,
    lng DOUBLE PRECISION NOT NULL,
    lat DOUBLE PRECISION NOT NULL,
    accept_time_raw VARCHAR NOT NULL,
    finish_time_raw VARCHAR NOT NULL,
    accept_ts TIMESTAMP NOT NULL,
    finish_ts TIMESTAMP NOT NULL,
    accept_gps_lng DOUBLE PRECISION,
    accept_gps_lat DOUBLE PRECISION,
    finish_gps_lng DOUBLE PRECISION,
    finish_gps_lat DOUBLE PRECISION,
    ds VARCHAR NOT NULL,
    duration_minutes DOUBLE PRECISION NOT NULL,
    distance_km DOUBLE PRECISION,
    gps_status VARCHAR NOT NULL,
    is_overnight_rollover BOOLEAN NOT NULL,
    batch_id VARCHAR NOT NULL,
    source_file VARCHAR NOT NULL,
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (city_std, order_id)
);

CREATE TABLE IF NOT EXISTS source_lade.pickup_data (
    city_std VARCHAR NOT NULL,
    order_id VARCHAR NOT NULL,
    region_id BIGINT NOT NULL,
    courier_id BIGINT NOT NULL,
    aoi_id BIGINT NOT NULL,
    aoi_type BIGINT NOT NULL,
    lng DOUBLE PRECISION NOT NULL,
    lat DOUBLE PRECISION NOT NULL,
    accept_time_raw VARCHAR NOT NULL,
    finish_time_raw VARCHAR NOT NULL,
    time_window_start_raw VARCHAR,
    time_window_end_raw VARCHAR,
    accept_ts TIMESTAMP NOT NULL,
    finish_ts TIMESTAMP NOT NULL,
    time_window_start_ts TIMESTAMP,
    time_window_end_ts TIMESTAMP,
    accept_gps_lng DOUBLE PRECISION,
    accept_gps_lat DOUBLE PRECISION,
    finish_gps_lng DOUBLE PRECISION,
    finish_gps_lat DOUBLE PRECISION,
    ds VARCHAR NOT NULL,
    duration_minutes DOUBLE PRECISION NOT NULL,
    sla_buffer_minutes DOUBLE PRECISION,
    is_sla_breached BOOLEAN NOT NULL,
    distance_km DOUBLE PRECISION,
    gps_status VARCHAR NOT NULL,
    is_overnight_rollover BOOLEAN NOT NULL,
    batch_id VARCHAR NOT NULL,
    source_file VARCHAR NOT NULL,
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (city_std, order_id)
);

CREATE TABLE IF NOT EXISTS source_lade.road_network (
    city_std VARCHAR NOT NULL,
    osm_id BIGINT NOT NULL,
    code BIGINT,
    fclass VARCHAR NOT NULL,
    has_name BOOLEAN NOT NULL,
    has_ref BOOLEAN NOT NULL,
    oneway VARCHAR,
    layer BIGINT,
    bridge VARCHAR,
    tunnel VARCHAR,
    assumed_speed_kmh DOUBLE PRECISION NOT NULL,
    length_m DOUBLE PRECISION NOT NULL,
    travel_time_sec DOUBLE PRECISION NOT NULL,
    start_lng_wgs84 DOUBLE PRECISION NOT NULL,
    start_lat_wgs84 DOUBLE PRECISION NOT NULL,
    end_lng_wgs84 DOUBLE PRECISION NOT NULL,
    end_lat_wgs84 DOUBLE PRECISION NOT NULL,
    geometry_wkt_3857 VARCHAR NOT NULL,
    batch_id VARCHAR NOT NULL,
    source_file VARCHAR NOT NULL,
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (city_std, osm_id)
);

CREATE TABLE IF NOT EXISTS source_lade.courier_trajectory (
    postman_id VARCHAR NOT NULL,
    ds VARCHAR NOT NULL,
    gps_time_raw VARCHAR NOT NULL,
    gps_ts TIMESTAMP NOT NULL,
    x_local_m DOUBLE PRECISION NOT NULL,
    y_local_m DOUBLE PRECISION NOT NULL,
    batch_id VARCHAR NOT NULL,
    source_file VARCHAR NOT NULL,
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (postman_id, ds, gps_time_raw)
);

-- Silver Dimensions (Notion Section C.4)
CREATE TABLE IF NOT EXISTS source_lade.dim_courier (
    city_std VARCHAR NOT NULL,
    courier_id BIGINT NOT NULL,
    active_days BIGINT NOT NULL,
    first_ds VARCHAR NOT NULL,
    last_ds VARCHAR NOT NULL,
    total_delivery_orders BIGINT NOT NULL,
    total_pickup_orders BIGINT NOT NULL,
    PRIMARY KEY (city_std, courier_id)
);

CREATE TABLE IF NOT EXISTS source_lade.dim_region (
    city_std VARCHAR NOT NULL,
    region_id BIGINT NOT NULL,
    distinct_aois BIGINT NOT NULL,
    total_orders BIGINT NOT NULL,
    centroid_lng DOUBLE PRECISION,
    centroid_lat DOUBLE PRECISION,
    PRIMARY KEY (city_std, region_id)
);

CREATE TABLE IF NOT EXISTS source_lade.dim_aoi (
    city_std VARCHAR NOT NULL,
    aoi_id BIGINT NOT NULL,
    region_id BIGINT NOT NULL,
    dominant_aoi_type BIGINT NOT NULL,
    centroid_lng DOUBLE PRECISION NOT NULL,
    centroid_lat DOUBLE PRECISION NOT NULL,
    total_orders BIGINT NOT NULL,
    PRIMARY KEY (city_std, aoi_id)
);

CREATE TABLE IF NOT EXISTS source_lade.dim_date (
    ds VARCHAR PRIMARY KEY,
    ref_date VARCHAR NOT NULL,
    month_num INTEGER NOT NULL,
    day_num INTEGER NOT NULL,
    day_of_week INTEGER NOT NULL,
    is_weekend BOOLEAN NOT NULL
);

-- Gold Analytics Serving Layer (Notion Sections E, J, K: UC1, UC3, UC4, UC5 + Backend Dashboard)
CREATE TABLE IF NOT EXISTS gold_analytics.dataset_profile (
    city_std VARCHAR NOT NULL,
    task_type VARCHAR NOT NULL,
    total_orders BIGINT NOT NULL,
    distinct_couriers BIGINT NOT NULL,
    distinct_regions BIGINT NOT NULL,
    distinct_aois BIGINT NOT NULL,
    min_ds VARCHAR NOT NULL,
    max_ds VARCHAR NOT NULL,
    missing_accept_gps_rate DOUBLE PRECISION NOT NULL,
    overnight_rollover_rate DOUBLE PRECISION NOT NULL,
    median_duration_min DOUBLE PRECISION NOT NULL,
    p90_duration_min DOUBLE PRECISION NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (city_std, task_type)
);

CREATE TABLE IF NOT EXISTS gold_analytics.agg_region_hourly (
    city_std VARCHAR NOT NULL,
    region_id BIGINT NOT NULL,
    ds VARCHAR NOT NULL,
    hour_of_day INTEGER NOT NULL,
    task_type VARCHAR NOT NULL,
    orders_accepted BIGINT NOT NULL,
    avg_duration_min DOUBLE PRECISION NOT NULL,
    median_duration_min DOUBLE PRECISION NOT NULL,
    centroid_lng DOUBLE PRECISION,
    centroid_lat DOUBLE PRECISION,
    PRIMARY KEY (city_std, region_id, ds, hour_of_day, task_type)
);

CREATE TABLE IF NOT EXISTS gold_analytics.agg_courier_daily (
    city_std VARCHAR NOT NULL,
    courier_id BIGINT NOT NULL,
    ds VARCHAR NOT NULL,
    task_type VARCHAR NOT NULL,
    order_count BIGINT NOT NULL,
    avg_duration_min DOUBLE PRECISION NOT NULL,
    median_duration_min DOUBLE PRECISION NOT NULL,
    active_span_hours DOUBLE PRECISION NOT NULL,
    est_travel_km DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (city_std, courier_id, ds, task_type)
);

CREATE TABLE IF NOT EXISTS gold_analytics.agg_aoi_daily (
    city_std VARCHAR NOT NULL,
    aoi_id BIGINT NOT NULL,
    ds VARCHAR NOT NULL,
    aoi_type BIGINT NOT NULL,
    order_count BIGINT NOT NULL,
    median_duration_min DOUBLE PRECISION NOT NULL,
    p90_duration_min DOUBLE PRECISION NOT NULL,
    centroid_lng DOUBLE PRECISION NOT NULL,
    centroid_lat DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (city_std, aoi_id, ds)
);

CREATE TABLE IF NOT EXISTS gold_analytics.gold_trajectory_step (
    postman_id VARCHAR NOT NULL,
    ds VARCHAR NOT NULL,
    gps_time_raw VARCHAR NOT NULL,
    gps_ts TIMESTAMP NOT NULL,
    x_local_m DOUBLE PRECISION NOT NULL,
    y_local_m DOUBLE PRECISION NOT NULL,
    dist_m DOUBLE PRECISION NOT NULL,
    dt_sec DOUBLE PRECISION NOT NULL,
    speed_mps DOUBLE PRECISION NOT NULL,
    is_signal_gap BOOLEAN NOT NULL,
    is_speed_jump BOOLEAN NOT NULL,
    PRIMARY KEY (postman_id, ds, gps_time_raw)
);
