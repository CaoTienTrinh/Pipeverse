-- Mục đích: Khởi tạo 4 bảng dữ liệu cốt lõi thuộc Pipeline 1 (`source_lade`) + Chỉ mục (INDEX) tăng tốc cho Backend API
-- Thiết kế tối ưu cho cả 4 Team (DE, Backend, Frontend, AI):
--   1. Dùng ngày chuẩn SQL `DATE` (`order_date`, `traj_date`) thay cho cột chuỗi `ds` gốc
--   2. Giữ đúng tên cột thời gian rõ nghĩa nghiệp vụ (`accept_time`, `delivery_time`, `pickup_time`, `gps_time`)
--   3. Tách rõ ranh giới `[AI INPUT]` (biết lúc nhận đơn) và `[AI TARGET]` (kết quả sau khi hoàn thành, cấm đưa vào Input dự đoán)

-- ============================================================================
-- 1. Bảng đơn giao hàng chặng cuối (LaDe-D, hệ tọa độ WGS84)
--    Khóa chính tổ hợp theo quy tắc K1: (city_std, order_id) - không join với pickup_data qua order_id
-- ============================================================================
CREATE TABLE IF NOT EXISTS source_lade.delivery_data (
    -- [NHÓM 1 - AI INPUT: Thông tin đơn & bối cảnh biết ngay tại thời điểm nhận đơn]
    city_std              VARCHAR NOT NULL,
    order_id              VARCHAR NOT NULL,
    order_date            DATE NOT NULL,
    region_id             BIGINT NOT NULL,
    courier_id            BIGINT NOT NULL,
    aoi_id                BIGINT NOT NULL,
    aoi_type              BIGINT NOT NULL,
    lng                   DOUBLE PRECISION NOT NULL,
    lat                   DOUBLE PRECISION NOT NULL,
    accept_time           TIMESTAMPTZ NOT NULL,
    accept_gps_lng        DOUBLE PRECISION,
    accept_gps_lat        DOUBLE PRECISION,
    has_accept_gps        BOOLEAN NOT NULL,
    distance_km           DOUBLE PRECISION,

    -- [NHÓM 2 - AI TARGET & THỐNG KÊ LỊCH SỬ: Chỉ biết sau khi giao xong - CẤM đưa vào Input dự đoán ETA]
    delivery_time         TIMESTAMPTZ NOT NULL,
    delivery_gps_lng      DOUBLE PRECISION,
    delivery_gps_lat      DOUBLE PRECISION,
    has_delivery_gps      BOOLEAN NOT NULL,
    duration_minutes      DOUBLE PRECISION NOT NULL,
    is_overnight_rollover BOOLEAN NOT NULL,

    -- [NHÓM 3 - TRUY VẾT HỆ THỐNG DATA ENGINEERING]
    batch_id              VARCHAR NOT NULL,
    source_file           VARCHAR NOT NULL,
    loaded_at             TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (city_std, order_id)
);

CREATE INDEX IF NOT EXISTS idx_delivery_city_date ON source_lade.delivery_data (city_std, order_date);
CREATE INDEX IF NOT EXISTS idx_delivery_city_region ON source_lade.delivery_data (city_std, region_id);
CREATE INDEX IF NOT EXISTS idx_delivery_city_aoi ON source_lade.delivery_data (city_std, aoi_id);

-- ============================================================================
-- 2. Bảng đơn lấy hàng kèm khung giờ hẹn SLA (LaDe-P, hệ tọa độ WGS84)
--    Khóa chính tổ hợp theo quy tắc K1: (city_std, order_id)
-- ============================================================================
CREATE TABLE IF NOT EXISTS source_lade.pickup_data (
    -- [NHÓM 1 - AI INPUT: Thông tin đơn, khung giờ khách hẹn & bối cảnh lúc nhận đơn]
    city_std              VARCHAR NOT NULL,
    order_id              VARCHAR NOT NULL,
    order_date            DATE NOT NULL,
    region_id             BIGINT NOT NULL,
    courier_id            BIGINT NOT NULL,
    aoi_id                BIGINT NOT NULL,
    aoi_type              BIGINT NOT NULL,
    lng                   DOUBLE PRECISION NOT NULL,
    lat                   DOUBLE PRECISION NOT NULL,
    accept_time           TIMESTAMPTZ NOT NULL,
    time_window_start     TIMESTAMPTZ,
    time_window_end       TIMESTAMPTZ,
    accept_gps_lng        DOUBLE PRECISION,
    accept_gps_lat        DOUBLE PRECISION,
    has_accept_gps        BOOLEAN NOT NULL,
    distance_km           DOUBLE PRECISION,

    -- [NHÓM 2 - AI TARGET & THỐNG KÊ SLA: Chỉ biết sau khi lấy hàng xong - CẤM đưa vào Input dự đoán]
    pickup_time           TIMESTAMPTZ NOT NULL,
    pickup_gps_lng        DOUBLE PRECISION,
    pickup_gps_lat        DOUBLE PRECISION,
    has_pickup_gps        BOOLEAN NOT NULL,
    duration_minutes      DOUBLE PRECISION NOT NULL,
    sla_buffer_minutes    DOUBLE PRECISION,
    is_sla_breached       BOOLEAN NOT NULL,
    is_overnight_rollover BOOLEAN NOT NULL,

    -- [NHÓM 3 - TRUY VẾT HỆ THỐNG DATA ENGINEERING]
    batch_id              VARCHAR NOT NULL,
    source_file           VARCHAR NOT NULL,
    loaded_at             TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (city_std, order_id)
);

CREATE INDEX IF NOT EXISTS idx_pickup_city_date ON source_lade.pickup_data (city_std, order_date);
CREATE INDEX IF NOT EXISTS idx_pickup_city_region ON source_lade.pickup_data (city_std, region_id);
CREATE INDEX IF NOT EXISTS idx_pickup_city_aoi ON source_lade.pickup_data (city_std, aoi_id);

-- ============================================================================
-- 3. Bảng mạng lưới đường bộ đô thị (quy đổi đầu-cuối sang WGS84 cho bản đồ Frontend)
-- ============================================================================
CREATE TABLE IF NOT EXISTS source_lade.road_network (
    city_std          VARCHAR NOT NULL,
    osm_id            BIGINT NOT NULL,
    code              BIGINT,
    fclass            VARCHAR NOT NULL,
    has_name          BOOLEAN NOT NULL,
    has_ref           BOOLEAN NOT NULL,
    oneway            VARCHAR,
    layer             BIGINT,
    bridge            VARCHAR,
    tunnel            VARCHAR,
    assumed_speed_kmh DOUBLE PRECISION NOT NULL,
    length_m          DOUBLE PRECISION NOT NULL,
    travel_time_sec   DOUBLE PRECISION NOT NULL,
    start_lng_wgs84   DOUBLE PRECISION NOT NULL,
    start_lat_wgs84   DOUBLE PRECISION NOT NULL,
    end_lng_wgs84     DOUBLE PRECISION NOT NULL,
    end_lat_wgs84     DOUBLE PRECISION NOT NULL,
    geometry_wkt_3857 VARCHAR NOT NULL,
    batch_id          VARCHAR NOT NULL,
    source_file       VARCHAR NOT NULL,
    loaded_at         TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (city_std, osm_id)
);

CREATE INDEX IF NOT EXISTS idx_road_city_fclass ON source_lade.road_network (city_std, fclass);

-- ============================================================================
-- 4. Bảng quỹ đạo di chuyển shipper 20 giây (hệ tọa độ mét ẩn danh độc lập theo quy tắc K2)
-- ============================================================================
CREATE TABLE IF NOT EXISTS source_lade.courier_trajectory (
    postman_id  VARCHAR NOT NULL,
    traj_date   DATE NOT NULL,
    gps_time    TIMESTAMPTZ NOT NULL,
    x_local_m   DOUBLE PRECISION NOT NULL,
    y_local_m   DOUBLE PRECISION NOT NULL,
    batch_id    VARCHAR NOT NULL,
    source_file VARCHAR NOT NULL,
    loaded_at   TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (postman_id, gps_time)
);

CREATE INDEX IF NOT EXISTS idx_traj_date ON source_lade.courier_trajectory (traj_date);
