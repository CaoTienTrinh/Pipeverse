-- Mục đích: Kết hợp không gian giữa cụm điểm giao nhận AOI (LaDe) và điểm POI (OpenStreetMap)
-- Tối ưu hiệu năng cho Backend Map API:
--   1. Lưu sẵn kết quả vào bảng tổng hợp vật lý `source_lade.lade_osm_combined` (Materialized Summary Table, có PK & INDEX)
--      để API Backend truy vấn trực tiếp < 5ms mà KHÔNG phải tính lại khoảng cách Haversine lúc SELECT
--   2. View nguồn `source_lade.vw_lade_osm_combined_src` được `WarehouseLoader.refresh_lade_osm_combined()` chạy làm mới
--      trong 1 transaction sau mỗi đợt nạp batch LaDe hoặc OpenStreetMap (tương thích đồng thời PostgreSQL & DuckDB)

CREATE TABLE IF NOT EXISTS source_lade.lade_osm_combined (
    city_std                 VARCHAR NOT NULL,
    aoi_id                   BIGINT NOT NULL,
    region_id                BIGINT NOT NULL,
    dominant_aoi_type        BIGINT NOT NULL,
    centroid_lng             DOUBLE PRECISION NOT NULL,
    centroid_lat             DOUBLE PRECISION NOT NULL,
    total_orders             BIGINT NOT NULL,
    avg_duration_min         DOUBLE PRECISION NOT NULL,
    nearby_osm_amenities_1km BIGINT NOT NULL,
    amenity_count            BIGINT NOT NULL,
    shop_count               BIGINT NOT NULL,
    PRIMARY KEY (city_std, aoi_id)
);

CREATE INDEX IF NOT EXISTS idx_lade_osm_city_orders
    ON source_lade.lade_osm_combined (city_std, total_orders);

CREATE OR REPLACE VIEW source_lade.vw_lade_osm_combined_src AS
WITH aoi_summary AS (
    SELECT
        city_std,
        aoi_id,
        MIN(region_id) AS region_id,
        MIN(aoi_type) AS dominant_aoi_type,
        AVG(lng) AS centroid_lng,
        AVG(lat) AS centroid_lat,
        COUNT(*) AS total_orders,
        AVG(duration_minutes) AS avg_duration_min
    FROM (
        SELECT city_std, aoi_id, region_id, aoi_type, lng, lat, duration_minutes
        FROM source_lade.delivery_data
        UNION ALL
        SELECT city_std, aoi_id, region_id, aoi_type, lng, lat, duration_minutes
        FROM source_lade.pickup_data
    ) u
    GROUP BY city_std, aoi_id
)
SELECT
    a.city_std,
    a.aoi_id,
    a.region_id,
    a.dominant_aoi_type,
    a.centroid_lng,
    a.centroid_lat,
    a.total_orders,
    a.avg_duration_min,
    COUNT(g.osm_id) AS nearby_osm_amenities_1km,
    COUNT(CASE WHEN g.category = 'amenity' THEN 1 END) AS amenity_count,
    COUNT(CASE WHEN g.category = 'shop' THEN 1 END) AS shop_count
FROM aoi_summary a
LEFT JOIN source_external.geographic_data g
    ON a.city_std = g.city_std
   AND ABS(a.centroid_lat - g.lat) <= 0.01
   AND ABS(a.centroid_lng - g.lng) <= 0.012
   AND (
       6371.0 * 2.0 * ASIN(SQRT(
           POWER(SIN(RADIANS(g.lat - a.centroid_lat) / 2.0), 2) +
           COS(RADIANS(a.centroid_lat)) * COS(RADIANS(g.lat)) *
           POWER(SIN(RADIANS(g.lng - a.centroid_lng) / 2.0), 2)
       ))
   ) <= 1.0
GROUP BY
    a.city_std,
    a.aoi_id,
    a.region_id,
    a.dominant_aoi_type,
    a.centroid_lng,
    a.centroid_lat,
    a.total_orders,
    a.avg_duration_min;
