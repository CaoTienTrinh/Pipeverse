-- ============================================================================
-- lade_osm_combined.sql — Cross-Pipeline View (LaDe AOI x OpenStreetMap Amenities)
-- Criteria: Same city_std & WGS84 bounding-box / Haversine proximity <= 1.0 km
-- ============================================================================

CREATE OR REPLACE VIEW gold_analytics.lade_osm_combined AS
SELECT
    a.city_std,
    a.aoi_id,
    a.region_id,
    a.dominant_aoi_type,
    a.centroid_lng,
    a.centroid_lat,
    a.total_orders,
    COUNT(g.osm_id) AS nearby_osm_amenities_1km,
    COUNT(CASE WHEN g.category = 'amenity' THEN 1 END) AS amenity_count,
    COUNT(CASE WHEN g.category = 'shop' THEN 1 END) AS shop_count
FROM source_lade.dim_aoi a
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
    a.total_orders;
