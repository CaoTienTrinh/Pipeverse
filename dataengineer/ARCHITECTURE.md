# Kiến Trúc Hệ Thống, Chức Năng & Use Case — Pipeverse Data Engineer

Tài liệu đặc tả kiến trúc trực quan cho phân hệ **Pipeverse Data Engineer** (`dataengineer/`), tập trung vào 3 góc nhìn: **Sơ đồ hệ thống (System & Data Flow)**, **Kiến trúc chức năng (Functional Modules)** và **Sơ đồ & ma trận Use Case (`BE-18..BE-25`, `DE-01..DE-04`)**.

> Xem hướng dẫn cài đặt, lệnh `curl` và Runbook vận hành đầy đủ tại [REPORT.md](./REPORT.md).

---

## 1. Sơ đồ kiến trúc hệ thống (System Architecture)

### 1.1. Giải thích khái niệm các tầng dữ liệu (`Raw → Bronze → Silver → Gold`)

Hệ thống sử dụng **Kiến trúc Medallion (Huy chương)** — một chuẩn phổ biến trong Data Engineering để tổ chức dữ liệu theo từng mức độ "tinh chế" tăng dần (từ thô → sạch → tổng hợp sẵn), giúp vừa **không bao giờ mất dữ liệu gốc**, vừa **phản hồi báo cáo cực nhanh**.

| Tầng dữ liệu | Hiểu đơn giản là gì? | Ví dụ cụ thể trong hệ thống này |
|---|---|---|
| **Raw** *(Nguyên bản)* | Lưu nguyên vẹn 100% file/JSON lúc mới nhận về (kèm mã kiểm tra `SHA-256`), tuyệt đối không sửa. | File JSON gốc lấy từ Open-Meteo / OpenStreetMap lưu tại `storage/raw_storage/` để có thể **chạy lại (Replay)** bất cứ lúc nào mà không cần gọi lại API ngoài. |
| **Bronze** *(Tầng Đồng — Thô có cấu trúc)* | Dữ liệu đã được giải nén và chuyển sang định dạng bảng chuẩn (Parquet + DuckDB) nhưng **giữ nguyên từng dòng gốc**, chưa lọc lỗi hay tính toán nghiệp vụ. | Bảng `bronze.delivery_sh` vẫn giữ chuỗi giờ dạng `"05-01 08:30:00"`, có thể còn dòng bị thiếu thông tin hoặc tọa độ GPS nhiễu. |
| **Quarantine** *(Tầng Cách ly)* | "Phòng cách ly" chứa riêng các dòng dữ liệu bẩn/vi phạm luật kiểm định để kỹ sư kiểm tra, không cho lọt sang tầng sạch. | Bảng `quarantine.delivery_sh` lưu các dòng bị thiếu `order_id` hoặc sai định dạng thời gian kèm cột lý do lỗi. |
| **Silver** *(Tầng Bạc — Chi tiết đã làm sạch)* | Dữ liệu **từng đơn hàng chi tiết nhưng đã sạch và chuẩn hóa**: gộp chung 5 thành phố, đổi ngày giờ chuẩn, gắn cờ lọc tọa độ/thời gian bất thường, tính sẵn các cột nghiệp vụ cơ bản. | Bảng `silver.delivery_tasks`, `silver.pickup_tasks`, `silver.unified_tasks` đã có sẵn `duration_min` (số phút xử lý), `sla_status` (`EARLY`/`IN_WINDOW`/`LATE`), và ô lưới tọa độ bản đồ (`500m`/`100m`). |
| **Gold** *(Tầng Vàng — Tổng hợp sẵn cho API/BI)* | Các bảng **đã tính tổng hợp sẵn (Mart)** theo từng góc nhìn báo cáo (`COUNT`, `AVG`, `MEDIAN`, `P90`, `P95`, `% SLA`...) để API và Dashboard đọc trực tiếp. | 8 bảng `gold.*` (`gold.time_trends`, `gold.pickup_sla`, `gold.courier_metrics`...) phục vụ thẳng 8 Use Case `BE-18` → `BE-25`. |
| **Meta** *(Siêu dữ liệu & Nhật ký)* | Lưu thông tin quản trị về chính dữ liệu: lịch sử chạy pipeline, cấu trúc cột tự trích xuất, kết quả kiểm tra chất lượng và cảnh báo đổi cột. | `meta.ingestion_runs`, `meta.schema_registry`, `meta.quality_runs`, `meta.schema_drift_events`. |

> [!TIP]
> **Ý nghĩa của bước `Silver → Gold` là gì?**
> - **Silver** vẫn chứa hàng triệu dòng đơn hàng chi tiết (1 dòng = 1 đơn hàng). Nếu Dashboard/API mỗi lần mở lên đều phải quét và tính lại trên hàng triệu dòng sẽ chậm (vài giây) và dễ lệch công thức giữa các biểu đồ.
> - Bước **`Silver → Gold`** thực hiện **tính toán và gom nhóm trước** (theo ngày, theo giờ, theo khu vực, theo shipper, theo ô bản đồ...) thành 8 bảng gọn nhẹ. Nhờ đó, toàn bộ 8 API phân tích (`BE-18` → `BE-25`) chỉ cần đọc thẳng từ **Gold** với thời gian phản hồi **`< 15ms`** và luôn thống nhất một chuẩn số liệu duy nhất.

### 1.2. Kiến trúc Lakehouse tổng thể (End-to-End)

```mermaid
flowchart LR
    subgraph SRC["1. Nguồn dữ liệu (Data Sources)"]
        S1["LaDe Dataset\n(CSV/TSV, .pkl.xz, ZIP/GZ/XZ, WKT)"]
        S2["External Upload\n(Service ngoài đẩy file nén)"]
        S3["Open-Meteo API\n(Archive & Forecast Weather)"]
        S4["OpenStreetMap Overpass API\n(POI & Hạ tầng đô thị)"]
    end

    subgraph ORCH["2. Ingestion & Orchestration"]
        API_IN["FastAPI Webhooks (:8080)\nX-Webhook-Secret"]
        PREF["Prefect 3.8.8 Server (:4200)\n7 Deployments (prefect.yaml)"]
        P1["Pipeline 1: Lossless Sync\nDecompress + Detect + Schema"]
        P2["Pipeline 2: External Crawlers\nGrid Tiling + Mirror + Retry"]
    end

    subgraph LAKE["3. Lakehouse Storage (MinIO :9100 + DuckDB)"]
        RAW["Raw Layer (Immutable)\nstorage/raw_storage/ + MinIO raw/\n(SHA-256 Manifest)"]
        BRZ["Bronze Layer (Parquet ZSTD)\nbronze.delivery_*, pickup_*, roads,\next_osm_places, ext_weather_*"]
        QG["Data Quality & Drift Gate\n3 Contracts + Schema Drift\n-> quarantine.*"]
        SLV["Silver Layer (3 bảng)\nsilver.delivery_tasks\nsilver.pickup_tasks\nsilver.unified_tasks"]
        GLD["Gold Layer (8 Marts)\ntime_trends, region_performance,\ncourier_metrics, duration_*,\npickup_sla, spatial_density_grid,\nmode_comparison"]
        META["Metadata & Audit (meta.*)\ningestion_runs, schema_registry,\nquality_runs, schema_drift_events"]
    end

    subgraph SERVE["4. Serving & Consumers"]
        API_BIZ["Logistics Analytics API\n/api/v1/logistics/* (BE-18..25)"]
        API_QA["Quality & Drift API\n/api/v1/quality/*"]
        API_SQL["Metadata & Inspection API\n/warehouse/tables, /query/preview,\n/query/stats, /schemas"]
        CON["Consumers\nFE Dashboard / BI / Analyst / B2B"]
    end

    S1 --> API_IN
    S2 --> API_IN
    S3 --> API_IN
    S4 --> API_IN
    API_IN --> PREF
    PREF --> P1
    PREF --> P2

    P1 --> BRZ
    P1 --> META
    P2 --> RAW --> BRZ

    BRZ --> QG
    QG -->|"Valid rows"| SLV --> GLD
    QG -->|"Bad rows & Drift"| META

    GLD --> API_BIZ --> CON
    META --> API_QA --> CON
    BRZ --> API_SQL --> CON
    GLD --> API_SQL
```

### 1.3. Luồng xử lý chi tiết Pipeline 1 (Medallion & Data Quality Gate)

```mermaid
flowchart TD
    IN["File đầu vào (LaDe local / Upload Webhook)"]
    DEC["1. Decompressor (magic-byte)\nHỗ trợ .zip, .gz, .xz, .tar.gz, .pkl.xz\nChặn Zip-Slip"]
    DET["2. File & Type Detector\nPhân biệt CSV/TSV/Parquet/JSON/Pickle\nChuẩn hóa kiểu cột"]
    EXT["3. Schema Extractor\nGắn nhãn WGS84, WKT, MM-DD, ID\n-> meta.schema_registry + MinIO schemas/"]
    DRF["4. Schema Drift Detector\nSo sánh bản cũ vs bản mới\n(Breaking / Non-breaking) -> meta.schema_drift_events"]
    BRZ["5. Bronze Storage\nMinIO bronze/*.parquet (ZSTD)\nDuckDB bronze.*"]
    QC["6. Data Quality Engine\nÁp dụng 3 Contracts (6 loại luật)"]
    Q_BAD["Quarantine Tables\nquarantine.* + lý do lỗi\n-> meta.quality_runs"]
    SLV["7. Silver Layer (silver_logistics.py)\nParse MM-DD (year=2021), duration_min,\nis_valid_duration (<=24h), City BBox,\nSLA (EARLY/IN_WINDOW/LATE), Grid 500m & 100m"]
    GLD["8. Gold Layer (gold_logistics.py)\n8 Pre-aggregated Marts (< 15ms query)"]
    API["9. FastAPI Logistics Router\n8 Endpoints BE-18 -> BE-25"]

    IN --> DEC --> DET --> EXT --> DRF --> BRZ --> QC
    QC -->|"Vi phạm rule (error)"| Q_BAD
    QC -->|"Đạt chuẩn"| SLV --> GLD --> API
```

### 1.4. Luồng xử lý chi tiết Pipeline 2 (External Crawlers & Offline Replay)

```mermaid
sequenceDiagram
    autonumber
    participant Caller as Client / Prefect Schedule
    participant API as FastAPI Webhook (:8080)
    participant Crawler as OSM / Open-Meteo Collector
    participant ExtAPI as Public API (Overpass / Open-Meteo)
    participant Raw as Raw Storage (SHA-256)
    participant LH as MinIO + DuckDB Warehouse

    Caller->>API: POST /webhooks/crawl/{openstreetmap|open-meteo}
    API->>Crawler: Khởi tạo batch_id (hoặc resume_batch_id)
    loop Từng thành phố / từng ô Grid Tile (0.12 deg)
        Crawler->>ExtAPI: HTTP Request (Retry 3x + Mirror Fallback)
        ExtAPI-->>Crawler: JSON Payload
        Crawler->>Raw: Lưu nguyên bản + metadata.json (SHA-256)
    end
    Crawler->>Raw: Parse từ Raw JSON -> Polars DataFrame
    Crawler->>LH: Upload raw/ + bronze/*.parquet lên MinIO
    Crawler->>LH: Idempotent UPSERT vào DuckDB (theo Primary Key)
    API-->>Caller: Trả về batch_id, record_count, status=loaded

    Note over Caller,LH: Nhánh Replay Offline (không gọi lại API ngoài)
    Caller->>API: POST /webhooks/crawl/replay (source_name, batch_id)
    API->>Raw: Đọc lại Raw JSON đã lưu
    Raw->>LH: Parse lại & UPSERT lại vào MinIO + DuckDB
```

### 1.5. Kiến trúc triển khai Docker & Đồng bộ đa máy

```mermaid
flowchart LR
    subgraph MA["Máy A (Developer / Producer)"]
        A_API["de-fastapi :8080"]
        A_PREF["de-prefect-server :4200"]
        A_MINIO["de-minio :9100/:9101"]
        A_DB["storage/warehouse.duckdb"]
        A_API --- A_DB
        A_API --- A_MINIO
        A_API --- A_PREF
    end

    subgraph SYNC["Tầng Đồng Bộ (Versioned Sync)"]
        GIT["Git Repository\nCode + prefect.yaml +\nwarehouse.duckdb.dvc"]
        DVC["Shared MinIO / S3 Remote\nDVC Cache + Parquet Layers"]
    end

    subgraph MB["Máy B (Developer / Server khác)"]
        B_API["de-fastapi :8080"]
        B_PREF["de-prefect-server :4200"]
        B_DB["storage/warehouse.duckdb"]
        B_API --- B_DB
        B_API --- B_PREF
    end

    A_DB -->|"sync_duckdb.sh dvc-push\n(CHECKPOINT + DVC)"| DVC
    MA -->|"git push"| GIT
    GIT -->|"git pull +\nprefect deploy --all"| MB
    DVC -->|"sync_duckdb.sh dvc-pull"| B_DB
```

---

## 2. Kiến trúc chức năng (Functional Architecture)

### 2.1. Sơ đồ phân rã khối chức năng & ánh xạ mã nguồn

```mermaid
flowchart TD
    ROOT["Pipeverse Data Engineer (dataengineer/)"]

    F1["1. Ingestion & Schema\nsrc/extractors/\n- decompressor.py\n- file_detector.py\n- type_normalizer.py\n- schema_extractor.py"]
    F2["2. External Crawling\nsrc/crawlers/ + configs/sources/\n- base.py (HTTP/SHA-256/Manifest)\n- openstreetmap.py (Grid/Mirror)\n- open_meteo.py (Archive/Forecast)"]
    F3["3. Medallion Transform\nsrc/transforms/\n- silver_logistics.py\n- gold_logistics.py"]
    F4["4. Data Governance\nsrc/quality/\n- contracts.py (3 Contracts)\n- engine.py (Quarantine)\n- schema_drift.py"]
    F5["5. Orchestration & Storage\nsrc/flows/ + storage.py + warehouse.py\n- sync_pipeline.py\n- medallion_pipeline.py\n- external_pipeline.py\n- lade_pipeline.py"]
    F6["6. Serving & Query API\nsrc/api/\n- main.py (Webhooks/Query/Crawl)\n- logistics.py (BE-18..BE-25)\n- quality.py (Quality/Drift)"]

    ROOT --> F1
    ROOT --> F2
    ROOT --> F3
    ROOT --> F4
    ROOT --> F5
    ROOT --> F6
```

### 2.2. Bảng phân trách nhiệm từng khối chức năng

| Khối chức năng | Thành phần chính | Đầu vào | Đầu ra | Giá trị cốt lõi |
|---|---|---|---|---|
| **1. Ingestion & Schema** | `decompressor`, `file_detector`, `type_normalizer`, `schema_extractor` | File nén/thô từ LaDe hoặc Webhook Upload | Parquet ZSTD trên MinIO + bảng `bronze.*` + `meta.schema_registry` | Giải nén an toàn theo magic-byte, không mất dữ liệu gốc, tự hiểu ngữ nghĩa cột (`WGS84`, `WKT`, `MM-DD`) |
| **2. External Crawling** | `OpenStreetMapCollector`, `OpenMeteoCollector`, `RawBatchWriter` | YAML configs (`openstreetmap.yaml`, `open_meteo.yaml`) + Public APIs | Raw JSON kèm SHA-256 + `bronze.ext_osm_places`, `ext_weather_hourly`, `ext_weather_daily` | Chống lỗi mạng (retry/mirror/resume), cô lập lỗi giữa các nguồn, replay offline và UPSERT chống trùng |
| **3. Medallion Transform** | `silver_logistics.py`, `gold_logistics.py` | `bronze.delivery_*`, `bronze.pickup_*` | 3 bảng `silver.*` + 8 bảng `gold.*` | Chuẩn hóa thời gian, lọc outlier, tính SLA lấy hàng, gom lưới không gian 500m/100m, tối ưu tốc độ query `< 15ms` |
| **4. Data Governance** | `contracts.py`, `engine.py`, `schema_drift.py` | Bảng Bronze & Schema Registry | `quarantine.*`, `meta.quality_runs`, `meta.schema_drift_events` | Chặn dữ liệu bẩn trước khi vào Silver/Gold, cảnh báo thay đổi cấu trúc (`breaking` vs `non-breaking`) |
| **5. Orchestration & Sync** | Prefect 3.8.8 (`prefect.yaml`), `warehouse.py`, `storage.py`, `sync_duckdb.sh` | Trigger từ Webhook / Cron / CLI | 7 Deployments + Snapshot DuckDB/DVC trên MinIO | Tách biệt quản lý luồng chạy, đồng bộ dữ liệu thật gắn chặt với Git commit giữa nhiều máy |
| **6. Serving & Query API** | FastAPI (`main.py`, `logistics.py`, `quality.py`) | HTTP REST Requests | JSON Analytics (`BE-18..25`), Quality Audit, Ad-hoc SQL & Polars Stats | Một cổng thống nhất cho cả vận hành pipeline, kiểm soát chất lượng và phục vụ Dashboard/BI |

---

## 3. Kiến trúc Use Case (Use Case Architecture)

### 3.1. Sơ đồ Actor — Use Case — Data Layer

```mermaid
flowchart LR
    subgraph ACT["Tác nhân (Actors)"]
        A1["Business Analyst /\nFrontend Dashboard"]
        A2["Data Engineer /\nPipeline Operator"]
        A3["External Service /\nScheduler"]
    end

    subgraph UC_C["Nhóm C: Phân tích Giao nhận (BE-18..BE-25)"]
        BE18["BE-18: Xu hướng thời gian"]
        BE19["BE-19: Hiệu suất khu vực"]
        BE20["BE-20: Năng suất shipper"]
        BE21["BE-21: Thời gian giao hàng"]
        BE22["BE-22: Thời gian lấy hàng"]
        BE23["BE-23: SLA khung giờ lấy hàng"]
        BE24["BE-24: Mật độ không gian"]
        BE25["BE-25: So sánh Giao vs Lấy"]
    end

    subgraph UC_DE["Nhóm Nền tảng Dữ liệu (DE-01..DE-04)"]
        DE01["DE-01: Upload & Sync file nén"]
        DE02["DE-02: Kiểm định Quality & Drift"]
        DE03["DE-03: Crawl OSM & Thời tiết"]
        DE04["DE-04: Ad-hoc SQL & Polars Query"]
    end

    subgraph DATA["Tầng dữ liệu phục vụ"]
        G_MARTS["8 Gold Marts (gold.*)"]
        M_META["Metadata & Quarantine\n(meta.*, quarantine.*)"]
        B_RAW["Bronze & External Tables\n(bronze.*, MinIO Parquet)"]
    end

    A1 --> BE18 & BE19 & BE20 & BE21 & BE22 & BE23 & BE24 & BE25
    A1 --> DE04
    A2 --> DE01 & DE02 & DE03 & DE04
    A3 --> DE01 & DE03

    BE18 & BE19 & BE20 & BE21 & BE22 & BE23 & BE24 & BE25 --> G_MARTS
    DE02 --> M_META
    DE01 & DE03 --> B_RAW
    DE04 --> B_RAW & G_MARTS
```

### 3.2. Ma trận truy vết Use Case (End-to-End Traceability)

| Mã UC | Tác nhân chính | Câu hỏi nghiệp vụ / Mục tiêu | Tầng xử lý | Bảng phục vụ (DuckDB) | FastAPI Endpoint |
|---|---|---|---|---|---|
| **BE-18** | Analyst / FE | Xu hướng sản lượng giao nhận theo ngày, giờ (`0–23h`), thứ trong tuần và giờ cao điểm? | Silver → Gold | `gold.time_trends` | `GET /api/v1/logistics/time-trend` |
| **BE-19** | Analyst / FE | Khu vực/thành phố nào có khối lượng đơn, số shipper và tốc độ xử lý cao/thấp nhất? | Silver → Gold | `gold.region_performance` | `GET /api/v1/logistics/regions` |
| **BE-20** | Analyst / FE | Xếp hạng năng suất shipper theo tổng đơn, đơn/ngày hoạt động và thời gian xử lý? | Silver → Gold | `gold.courier_metrics` | `GET /api/v1/logistics/couriers` |
| **BE-21** | Analyst / FE | Phân phối và các phân vị (`avg`, `median`, `p90`, `p95`) thời gian giao hàng? | Silver → Gold | `gold.duration_summary`, `gold.duration_buckets` | `GET /api/v1/logistics/delivery-duration` |
| **BE-22** | Analyst / FE | Phân phối và các phân vị (`avg`, `median`, `p90`, `p95`) thời gian lấy hàng? | Silver → Gold | `gold.duration_summary`, `gold.duration_buckets` | `GET /api/v1/logistics/pickup-duration` |
| **BE-23** | Analyst / FE | Tỷ lệ lấy hàng sớm (`EARLY`), đúng khung giờ (`IN_WINDOW`), trễ (`LATE`) và đạt deadline? | Silver → Gold | `gold.pickup_sla` | `GET /api/v1/logistics/pickup-sla` |
| **BE-24** | Analyst / FE | Mật độ điểm giao/nhận phân bố theo không gian tọa độ (`500m`/`100m` grid)? | Silver → Gold | `gold.spatial_density_grid` | `GET /api/v1/logistics/spatial-density` |
| **BE-25** | Analyst / FE | Khác biệt tổng thể và theo từng thành phố giữa nghiệp vụ Giao hàng và Lấy hàng? | Silver → Gold | `gold.mode_comparison` | `GET /api/v1/logistics/compare-modes` |
| **DE-01** | DE / Service ngoài | Tiếp nhận file nén đa định dạng, giải nén lossless, trích xuất schema tự động | Pipeline 1 | `bronze.*`, `meta.schema_registry` | `POST /webhooks/sync/upload`, `/webhooks/sync/lade` |
| **DE-02** | DE / QA | Kiểm định hợp đồng dữ liệu, cách ly dòng lỗi và cảnh báo Schema Drift | Quality Gate | `quarantine.*`, `meta.quality_runs`, `meta.schema_drift_events` | `GET/POST /api/v1/quality/*` |
| **DE-03** | DE / Scheduler | Làm giàu dữ liệu giao nhận với POI/hạ tầng OSM và thời tiết Open-Meteo (kèm Replay) | Pipeline 2 | `bronze.ext_osm_places`, `bronze.ext_weather_{hourly,daily}` | `POST /webhooks/crawl/{openstreetmap,open-meteo,replay}` |
| **DE-04** | Analyst / DE | Tra cứu danh mục bảng/schema, preview & thống kê Parquet trên MinIO; truy vấn SQL nội bộ qua DuckDB UI cục bộ (`READ_ONLY`) | Serving / Local OLAP | `bronze.*`, `silver.*`, `gold.*` & MinIO | `GET /warehouse/tables`, `GET /query/{preview,stats}`, DuckDB UI (`:4213`) |
