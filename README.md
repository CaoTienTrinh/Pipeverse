# Pipeverse — Data Exploration, Quality & Business Analytics Platform

Nền tảng khám phá, làm sạch và phân tích dữ liệu đa nguồn theo kiến trúc monorepo **Next.js 16 (React 19 + shadcn/ui + Modular D3.js) + NestJS 11 (Prisma/PostgreSQL 16) + Python 3.12 Analytics Service (FastAPI + Arq + Polars/DuckDB/PyArrow)**.

## Tài liệu chi tiết
- [docs/product-spec.md](docs/product-spec.md) — Đặc tả sản phẩm, 2 nhóm người dùng & trạng thái triển khai UC1–UC8
- [docs/architecture.md](docs/architecture.md) — Kiến trúc hệ thống 3 tầng, luồng dữ liệu & lộ trình
- [docs/visual-layer-d3.md](docs/visual-layer-d3.md) — Thiết kế tầng biểu đồ D3.js (11 loại biểu đồ + Auto-Dashboard 1-Pass)
- [docs/getting-started.md](docs/getting-started.md) — Cấu trúc thư mục đầy đủ, yêu cầu môi trường & hướng dẫn chạy trên macOS / Linux / Windows

## Tính năng hiện có
- **Tầng 1 — Nạp dữ liệu đa nguồn chuẩn hóa Parquet (`zstd`):** Upload trực tiếp `CSV/TSV`, `Excel (.xlsx)` (chọn sheet), `JSON / JSONL / NDJSON` (`recordsPath` + làm phẳng 1 cấp), `Parquet`, hoặc kéo từ **REST API doanh nghiệp** (bảo vệ chống SSRF, không lưu Bearer token vào DB).
- **Tầng 2 & Tầng 3 — Phân loại ngữ nghĩa & Profiling tự động (UC1–UC2):** Nhận diện **8 kiểu cột chính + 16 kiểu con** (`currency`, `percentage`, `duration`, `likert`, `level`, `binary`, `coordinate`, `admin_area`, `identifier`...) và **6 kiểu bộ dữ liệu** (`tabular`, `timeseries`, `survey`, `event_log`, `text`, `geo`), kèm xem trước DuckDB, cảnh báo chất lượng và `Sparkline` D3. Cho phép người dùng ghi đè kiểu chính & kiểu con.
- **Làm sạch có hướng dẫn & Version hóa bất biến (UC4):** 5 nhóm thao tác trên Polars (`drop_duplicates`, `fill_missing`, `handle_outliers`, `normalize_column`, `drop_columns`), tạo phiên bản Parquet mới bất biến và hoàn tác 1-click kèm `MissingMatrix` (Canvas).
- **Bảng Toàn cảnh Trực quan D3.js không filter (UC3):** Endpoint 1-pass `POST /datasets/:id/visual-board` đọc Parquet đúng 1 lần, dựng đồng thời **11 loại biểu đồ D3** (`Histogram`, `BoxPlot`, `BarChart`, `TimeSeries` kèm `d3-brush` zoom, `Scatter` Delaunay + OLS + lưới mật độ 2D, `Heatmap` tương quan & bảng chéo, `Treemap` `d3-hierarchy`, `Donut`, `LikertBar` phân kỳ, `QQPlot`, `MissingMatrix` Canvas) với xuất **PNG (2x) / SVG / CSV** và **Xem bảng**.
- **Phân tích Kinh doanh (Business Analyst — UC5/UC7):** Tự ánh xạ cột doanh thu/thời gian/sản phẩm/khách hàng, tính KPI & tăng trưởng kỳ, Pareto 80/20 (chuyển đổi **Treemap ↔ Bar Chart**), nhịp bán theo thứ/giờ, phân khúc khách hàng **RFM** (biểu đồ **Donut** + danh sách khách hàng có nguy cơ rời bỏ) và nhận định tiếng Việt.

## Cấu trúc Monorepo
- `apps/web`: Next.js 16.5 (Turbopack, App Router, React 19, Tailwind CSS 4, `shadcn/ui` v4 `@base-ui/react`, Modular D3.js)
- `apps/api`: NestJS 11 + Prisma 6 (PostgreSQL 16, Auth/JWT, Workspace, S3/Local Storage, Signed HMAC Python Client, Jobs/SSE)
- `services/analytics`: Python 3.12 (FastAPI + Arq worker + Polars + DuckDB + PyArrow + `fastexcel`)
- `packages/contracts`: TypeScript types & JSON Schemas dùng chung (`@pipeverse/contracts`)
- `infra`: `docker-compose.yml` cho PostgreSQL 16 (`127.0.0.1:5433`), Redis 7 (`6379`) và MinIO S3 (`9000` / Console `9001`)

## Khởi chạy nhanh

### 1. Tạo file môi trường & khởi động hạ tầng
```bash
cp .env.example .env
make infra-up   # hoặc: docker compose --env-file .env -f infra/docker-compose.yml up -d
```

### 2. Cài đặt dependencies & chạy migration
```bash
yarn install
yarn contracts:build
yarn db:generate
yarn db:migrate

cd services/analytics
/opt/homebrew/opt/python@3.12/bin/python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]"
cd ../..
```

### 3. Khởi chạy 4 tiến trình (4 terminal riêng)
```bash
# Terminal 1: NestJS API (http://localhost:4000, Swagger: /docs)
yarn dev:api

# Terminal 2: Python FastAPI (http://127.0.0.1:8000)
make dev-py

# Terminal 3: Python Arq Worker (auto-reload với --watch app)
make dev-worker

# Terminal 4: Next.js Web (http://localhost:3000)
yarn dev:web
```

### 4. Kiểm thử, Lint & Build
```bash
yarn lint
yarn test:api
yarn typecheck
yarn build
cd services/analytics && .venv/bin/ruff check app tests && .venv/bin/pytest -v
```
