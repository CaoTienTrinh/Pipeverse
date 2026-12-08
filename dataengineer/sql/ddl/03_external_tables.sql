-- Mục đích: Khởi tạo các bảng dữ liệu bên ngoài thuộc Pipeline 2 (`source_external`) + Chỉ mục (INDEX) cho Backend API
-- Chống trùng lặp tự động ở tầng Data Warehouse khi chạy cào nhiều lần qua khóa chính tự nhiên

-- 1. Điểm tiện ích & cửa hàng đô thị từ OpenStreetMap Overpass API — chống trùng theo `(osm_type, osm_id)`
CREATE TABLE IF NOT EXISTS source_external.geographic_data (
    osm_type    VARCHAR NOT NULL,
    osm_id      BIGINT NOT NULL,
    city_std    VARCHAR NOT NULL,
    lat         DOUBLE PRECISION NOT NULL,
    lng         DOUBLE PRECISION NOT NULL,
    place_name  VARCHAR,
    category    VARCHAR NOT NULL,
    subcategory VARCHAR,
    batch_id    VARCHAR NOT NULL,
    source_name VARCHAR NOT NULL,
    loaded_at   TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (osm_type, osm_id)
);

CREATE INDEX IF NOT EXISTS idx_osm_city_cat ON source_external.geographic_data (city_std, category);

-- 2. Dữ liệu thời tiết lịch sử theo giờ từ Open-Meteo API — chống trùng theo `(city_std, obs_time)`
--    Dùng `obs_date DATE` chuẩn SQL (thay cho `ds`) để khớp trực tiếp với `order_date DATE` của bảng đơn hàng
CREATE TABLE IF NOT EXISTS source_external.weather_data (
    city_std         VARCHAR NOT NULL,
    obs_time         TIMESTAMPTZ NOT NULL,
    obs_date         DATE NOT NULL,
    obs_hour         INTEGER NOT NULL,
    temperature_c    DOUBLE PRECISION NOT NULL,
    humidity_pct     DOUBLE PRECISION,
    precipitation_mm DOUBLE PRECISION NOT NULL,
    wind_speed_kmh   DOUBLE PRECISION,
    is_rainy         BOOLEAN NOT NULL,
    batch_id         VARCHAR NOT NULL,
    source_name      VARCHAR NOT NULL,
    loaded_at        TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (city_std, obs_time)
);

CREATE INDEX IF NOT EXISTS idx_weather_city_date ON source_external.weather_data (city_std, obs_date, obs_hour);

-- 3. Bảng mở rộng cho các tệp giao vận bên ngoài nhập qua FileImporter / WebCrawler (AC-13)
CREATE TABLE IF NOT EXISTS source_external.external_delivery_data (
    external_record_id VARCHAR PRIMARY KEY,
    source_name        VARCHAR NOT NULL,
    city_std           VARCHAR,
    lat                DOUBLE PRECISION,
    lng                DOUBLE PRECISION,
    payload_json       VARCHAR,
    batch_id           VARCHAR NOT NULL,
    loaded_at          TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);
