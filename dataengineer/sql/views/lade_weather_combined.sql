-- Mục đích: View kết hợp thời gian giữa lưu lượng đơn hàng theo giờ (LaDe) và thời tiết thực tế (Open-Meteo)
-- Tiêu chí liên kết (AC-12): Khớp trực tiếp theo `(city_std, order_date = obs_date, obs_hour)` kiểu DATE chuẩn SQL

CREATE OR REPLACE VIEW source_lade.lade_weather_combined AS
WITH lade_hourly AS (
    SELECT
        city_std,
        region_id,
        order_date,
        CAST(EXTRACT(HOUR FROM (accept_time AT TIME ZONE 'Asia/Shanghai')) AS INTEGER) AS obs_hour,
        task_type,
        COUNT(*) AS orders_accepted,
        AVG(duration_minutes) AS avg_duration_min
    FROM (
        SELECT city_std, region_id, order_date, accept_time, 'delivery' AS task_type, duration_minutes
        FROM source_lade.delivery_data
        UNION ALL
        SELECT city_std, region_id, order_date, accept_time, 'pickup' AS task_type, duration_minutes
        FROM source_lade.pickup_data
    ) u
    GROUP BY city_std, region_id, order_date, CAST(EXTRACT(HOUR FROM (accept_time AT TIME ZONE 'Asia/Shanghai')) AS INTEGER), task_type
)
SELECT
    h.city_std,
    h.region_id,
    h.order_date,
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
   AND h.order_date = w.obs_date
   AND h.obs_hour = w.obs_hour;
