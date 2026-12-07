-- Mục đích: View tổng hợp sẵn các chỉ số KPI theo Thành phố + Ngày (`order_date`) phục vụ nhanh API Dashboard tổng quan của Backend

CREATE OR REPLACE VIEW source_lade.vw_daily_city_kpi AS
SELECT
    city_std,
    order_date,
    'delivery' AS task_type,
    COUNT(*) AS total_orders,
    COUNT(DISTINCT courier_id) AS active_couriers,
    COUNT(DISTINCT region_id) AS active_regions,
    ROUND(AVG(duration_minutes), 2) AS avg_duration_min,
    SUM(CASE WHEN is_overnight_rollover THEN 1 ELSE 0 END) AS overnight_orders,
    0 AS sla_breached_orders
FROM source_lade.delivery_data
GROUP BY city_std, order_date

UNION ALL

SELECT
    city_std,
    order_date,
    'pickup' AS task_type,
    COUNT(*) AS total_orders,
    COUNT(DISTINCT courier_id) AS active_couriers,
    COUNT(DISTINCT region_id) AS active_regions,
    ROUND(AVG(duration_minutes), 2) AS avg_duration_min,
    SUM(CASE WHEN is_overnight_rollover THEN 1 ELSE 0 END) AS overnight_orders,
    SUM(CASE WHEN is_sla_breached THEN 1 ELSE 0 END) AS sla_breached_orders
FROM source_lade.pickup_data
GROUP BY city_std, order_date;
