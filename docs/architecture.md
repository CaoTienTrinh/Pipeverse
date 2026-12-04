# Kiến trúc Hệ thống: Next.js + NestJS + Python Analytics Service

## 1. Nguyên tắc phân vai

| Thành phần | Vai trò | Không làm |
|---|---|---|
| **Next.js 16 (`apps/web`)** | Giao diện (App Router, React 19, Tailwind CSS 4, `shadcn/ui` v4, Modular D3.js): upload đa định dạng, kết nối REST API, tổng quan, làm sạch có version, Bảng Toàn cảnh D3 không filter, Phân tích Kinh doanh | Không xử lý dữ liệu nặng |
| **NestJS 11 (`apps/api`)** | Cổng API + nghiệp vụ: Auth/JWT, Workspace, metadata (Prisma/PostgreSQL), phân quyền, presigned/local upload, điều phối job, ký HMAC sang Python | Không đọc nội dung dữ liệu người dùng |
| **Python 3.12 (`services/analytics`)** | Mọi thao tác chạm vào nội dung dữ liệu: đa nguồn ingest → Parquet `zstd`, nhận diện 3 tầng, profiling + sparkline, làm sạch, 11 loại chart payload + 1-pass Visual Board, Business Analyst (Pareto/RFM), DuckDB preview | Không quản lý user/quyền |

**Quy tắc cốt lõi:** Dữ liệu chỉ đi qua Python; NestJS chỉ giữ metadata và con trỏ object storage (`workspaces/<workspace_id>/...`). Nhờ vậy NestJS nhẹ, còn phần tính toán dữ liệu nặng ở Python có thể mở rộng độc lập.

---

## 2. Sơ đồ tổng thể

```text
 Browser (Next.js 16 + shadcn/ui + D3.js)
    │  REST + JWT + Job Polling/SSE
    ▼
 NestJS API (Prisma 6) ───────► PostgreSQL 16 (metadata, 13 bảng)
    │   │                       Redis 7 (Arq queue, health)
    │   └─ Presigned URL / PUT ─► Object Storage (MinIO S3 hoặc Local)
    │                              workspaces/<id>/{raw,parquet,profiles,results}/
    │  Signed HMAC HTTP (+ callback) ▲
    ▼                                │ đọc/ghi Parquet (zstd)
 Python Analytics (FastAPI + Arq) ───┘
    ├─ ingest/      : CSV, TSV, Excel (.xlsx), JSON/JSONL, Parquet & REST API (chống SSRF)
    ├─ typing/      : 8 kiểu cột chính + 16 kiểu con (Tầng 2) + 6 kiểu dataset (Tầng 3)
    ├─ profiling/   : thống kê, cảnh báo chất lượng, Sparkline → profile.json
    ├─ cleaning/    : 5 thao tác làm sạch trên Polars tạo Version Parquet bất biến
    ├─ charts/      : 11 loại ChartPayload D3 + 1-pass build_visual_board
    ├─ packs/retail/: Business Analyst (KPIs, tăng trưởng, Pareto 80/20, nhịp thứ/giờ, RFM)
    └─ api/query.py : DuckDB xem trước phân trang trực tiếp trên Parquet
```

---

## 3. Luồng dữ liệu chính đã triển khai

### 3.1. Nạp file đa định dạng (`CSV/TSV`, `Excel`, `JSON/JSONL`, `Parquet`)
1. Web gọi `POST /datasets` → Nest tạo `Dataset(UPLOADING)` + `DatasetVersion`, trả **presigned S3 URL** (hoặc signed local upload URL khi `STORAGE_DRIVER=local`).
2. Browser `PUT` file trực tiếp lên Object Storage (ở chế độ `local`, Express bỏ qua `express.json()` tại `/storage/local-upload/*` để truyền raw stream tới 50MB).
3. Web gọi `POST /datasets/:id/complete` → Nest tạo `Job(INGEST)` và ký HMAC gọi `POST /internal/jobs`.
4. Python Arq worker (`ingest_job`): đọc file thô qua `multi_reader.py` → chuyển về **Parquet (`zstd`)** → chạy `detector.py` & `profiler.py` → ghi Parquet + `profile.json` lên storage → gửi callback có ký HMAC `POST /internal/jobs/:id/done`.
5. Nest cập nhật `Dataset(READY)`, `currentVersionId`, bảng `columns` (`inferredType`, `inferredSubType`, `statsJson`). Nếu `submitJob` lỗi khi Python offline, Nest tự đánh dấu `FAILED` để không treo bản ghi.

### 3.2. Kết nối REST API doanh nghiệp (`POST /datasets/import-api`)
- Nest tạo dataset `source=API` và chuyển header/Bearer token **tạm thời** sang Python worker (**không lưu token/header xác thực vào PostgreSQL**).
- `api_connector.py` kiểm tra `validate_public_http_url` (chặn `localhost`, `.local`/`.internal`, mọi IP loopback/private/link-local/reserved, tắt redirect, giới hạn 25MB) rồi chuẩn hóa JSON về Parquet `zstd`.

### 3.3. Làm sạch & Version hóa bất biến (`POST /datasets/:id/clean`)
- Mỗi thao tác làm sạch (`clean_job`) đọc Parquet từ `parentVersion`, áp dụng các bước trên Polars, ghi **Parquet mới + `profile.json` mới**, đồng thời kế thừa `userType` và `userSubType` từ phiên bản cha.
- Người dùng xem lịch sử qua `GET /datasets/:id/versions` và hoàn tác tức thì qua `POST /datasets/:id/versions/:versionId/activate`.

### 3.4. Bảng Toàn cảnh D3.js 1-Pass & Business Analyst
- `POST /datasets/:id/visual-board`: Python đọc Parquet **1 lần duy nhất**, sinh đồng thời 3 nhóm biểu đồ (`overview`, `relationships`, `distributions`) với 11 loại biểu đồ D3 để hiển thị ngay không cần filter.
- `POST /datasets/:id/charts`: API vẽ đơn lẻ (0..12 cột) dùng cho các thành phần nhúng như `MissingMatrix` trong tab Chất lượng.
- `POST /datasets/:id/business-analysis`: tự ánh xạ vai trò cột và trả về KPIs, tăng trưởng nửa kỳ, Pareto 80/20 (kèm `BarChartPayload` & `TreemapPayload`), nhịp bán thứ/giờ (`TimeSeriesPayload`) và phân khúc RFM (`DonutPayload` + khách có nguy cơ rời bỏ).

---

## 4. Quyết định kỹ thuật cốt lõi

- **Monorepo:** Yarn Classic Workspaces (`apps/web`, `apps/api`, `packages/contracts`) + Python 3.12 service (`services/analytics`) + hạ tầng (`infra/`).
- **Database & ORM:** PostgreSQL 16 (cổng host mặc định `127.0.0.1:5433` để tránh đụng Postgres local `5432`) + Prisma 6 (13 bảng metadata, bổ sung `DatasetSource.API`, `Column.inferredSubType`, `Column.userSubType`).
- **Object Storage:** MinIO S3 (`cgr.dev/chainguard/minio:latest` trên cổng `9000/9001`, hỗ trợ `STORAGE_DRIVER=s3` hoặc `local`).
- **Async Worker:** Arq + Redis 7 (dev chạy kèm `--watch app` để tự reload).
- **Bảo mật giao tiếp nội bộ (`Nest ↔ Python`):** Ký **HMAC-SHA256** (`X-Service-Timestamp` + `X-Service-Signature`, cửa sổ chống replay ±60s) và kiểm soát chặt prefix `workspaces/<workspace_id>/`.
- **Hợp đồng dùng chung (`packages/contracts`):** Đồng bộ TypeScript (`src/index.ts`), JSON Schemas (`schemas/*.json`) và Pydantic v2 (`services/analytics/app/contracts/models.py`).
- **Visual Layer D3.js:** **React sở hữu DOM, D3 chỉ làm toán** (chi tiết tại [visual-layer-d3.md](visual-layer-d3.md)).

---

## 5. Cấu trúc Monorepo

```text
Pipeverse/
  apps/
    web/               # Next.js 16.5 (App Router, React 19, Tailwind 4, shadcn/ui v4, Modular D3.js)
    api/               # NestJS 11 + Prisma 6 (PostgreSQL 16)
  services/
    analytics/         # Python 3.12 (FastAPI + Arq + Polars/DuckDB/PyArrow/fastexcel)
  packages/
    contracts/         # TypeScript types + JSON Schemas (@pipeverse/contracts)
  infra/
    docker-compose.yml # PostgreSQL 16 (:5433), Redis 7 (:6379), MinIO (:9000/:9001)
  docs/
    product-spec.md    # Đặc tả sản phẩm, UC1–UC8 & trạng thái triển khai
    architecture.md    # Tài liệu kiến trúc này
    visual-layer-d3.md # Thiết kế chi tiết 11 biểu đồ D3 & VisualBoard
    getting-started.md # Hướng dẫn cài đặt & khởi chạy đa nền tảng
```

---

## 6. Lộ trình & Trạng thái xây dựng

1. **Phase 1 — Khung monorepo & hạ tầng:** **Hoàn thành** (Docker/local infra, Prisma 13 bảng, Auth/JWT + Workspace, Contracts, HMAC Nest ↔ Python, Healthcheck 3 tầng).
2. **Phase 2 — Nạp đa nguồn & Phân loại 3 tầng (UC1–UC2):** **Hoàn thành** (CSV/TSV/Excel/JSON/Parquet + REST API SSRF-safe, 8 kiểu + 16 kiểu con + 6 kiểu dataset, DuckDB preview, Sparklines).
3. **Phase 3 — Trực quan D3.js & Làm sạch có Version (UC3–UC4):** **Hoàn thành** (11 loại biểu đồ D3 + Brush Zoom + Canvas Missing Matrix + Bảng Toàn cảnh 1-Pass không filter + 5 thao tác làm sạch + Version Rollback).
4. **Phase 4 — Phân tích Kinh doanh & Domain Pack đầu tiên (UC5/UC7):** **Hoàn thành phần Retail Business Analyst** (KPIs, Pareto 80/20, nhịp thời gian, RFM). *Kế tiếp:* Kiểm định thống kê tổng quát (`t-test`, `ANOVA`, `chi-square`), Survey/Timeseries Packs, Bản đồ `d3-geo`.
5. **Phase 5 — Catalog & Ghép dữ liệu (UC6):** *Đang lên kế hoạch.*
6. **Phase 6 — AI hỏi đáp DuckDB read-only & Chia sẻ báo cáo (UC8):** *Đang lên kế hoạch.*
