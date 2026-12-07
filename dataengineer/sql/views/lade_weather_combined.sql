-- ============================================================================
-- lade_weather_combined.sql — Cross-Pipeline View (LaDe Hourly Ops x Weather)
-- Criteria: Joined on (city_std, ds, hour_of_day) under documented ref_year=2022
-- ============================================================================

CREATE OR REPLACE VIEW gold_analytics.lade_weather_combined AS
SELECT
    r.city_std,
    r.region_id,
    r.ds,
    r.hour_of_day,
    r.task_type,
    r.orders_accepted,
    r.avg_duration_min,
    r.median_duration_min,
    w.temperature_c,
    w.humidity_pct,
    w.precipitation_mm,
    w.wind_speed_kmh,
    w.is_rainy
FROM gold_analytics.agg_region_hourly r
LEFT JOIN source_external.weather_data w
    ON r.city_std = w.city_std
   AND r.ds = w.ds
   AND r.hour_of_day = w.obs_hour;
