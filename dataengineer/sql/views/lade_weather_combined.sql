-- ============================================================================
-- lade_weather_combined.sql — Cross-Pipeline View (docs/dataengineer-docs.md §10)
-- Joins LaDe hourly city-region volume/duration with Weather on (city_std, ds, hour)
-- ============================================================================

CREATE OR REPLACE VIEW source_lade.lade_weather_combined AS
WITH lade_hourly AS (
    SELECT
        city_std,
        region_id,
        ds,
        CAST(EXTRACT(HOUR FROM accept_ts) AS INTEGER) AS obs_hour,
        task_type,
        COUNT(*) AS orders_accepted,
        AVG(duration_minutes) AS avg_duration_min
    FROM (
        SELECT city_std, region_id, ds, accept_ts, 'delivery' AS task_type, duration_minutes
        FROM source_lade.delivery_data
        UNION ALL
        SELECT city_std, region_id, ds, accept_ts, 'pickup' AS task_type, duration_minutes
        FROM source_lade.pickup_data
    ) u
    GROUP BY city_std, region_id, ds, CAST(EXTRACT(HOUR FROM accept_ts) AS INTEGER), task_type
)
SELECT
    h.city_std,
    h.region_id,
    h.ds,
    h.obs_hour,
    h.task_type,
    h.orders_accepted,
    h.avg_duration_min,
    w.temperature_c,
    w.humidity_pct,
    w.precipitation_mm,
    w.wind_speed_kmh,
    w.is_rainy
FROM lade_hourly h
LEFT JOIN source_external.weather_data w
    ON h.city_std = w.city_std
   AND h.ds = w.ds
   AND h.obs_hour = w.obs_hour;
