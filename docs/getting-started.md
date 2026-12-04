# Hướng dẫn Cấu trúc Thư mục & Khởi chạy Dự án (Getting Started)

Tài liệu này hướng dẫn chi tiết **cấu trúc thư mục monorepo hiện tại**, **yêu cầu môi trường** và **cách cài đặt/khởi chạy trên macOS, Linux/WSL2 và Windows**.

---

## 1. Cấu trúc thư mục Monorepo

```text
Pipeverse/
├── apps/
│   ├── web/                       # Next.js 16.5 (Turbopack, React 19, Tailwind CSS 4, shadcn/ui v4, Modular D3.js)
│   │   └── src/
│   │       ├── app/
│   │       │   ├── page.tsx           # Danh sách Datasets, Upload File đa định dạng, Kết nối REST API & Readiness
│   │       │   ├── login/page.tsx     # Trang đăng nhập
│   │       │   ├── register/page.tsx  # Trang đăng ký (tự tạo Personal Workspace)
│   │       │   └── datasets/[id]/     # Trang phân tích Dataset (5 tab: Tổng quan | Cột | Làm sạch | Trực quan D3 | Kinh doanh)
│   │       ├── components/ui/     # Bộ component shadcn/ui v4 (@base-ui/react)
│   │       ├── context/           # AuthProvider + TopNav (auth-context.tsx)
│   │       ├── features/
│   │       │   ├── charts/        # VisualBoard (Auto-Dashboard 1-pass), ChartRenderer, core/ & 11 biểu đồ D3 + Sparkline
│   │       │   ├── cleaning/      # QualityCleaningPanel (Missing Matrix, gợi ý làm sạch, lịch sử & hoàn tác Version)
│   │       │   └── business/      # BusinessAnalystPanel (KPIs, Pareto Treemap/Bar, nhịp bán hàng, RFM Donut)
│   │       └── lib/               # API client (api.ts), sessionStorage JWT & utils
│   │
│   └── api/                       # Backend NestJS 11 + Prisma 6 (PostgreSQL 16)
│       ├── prisma/
│       │   ├── schema.prisma      # 13 bảng metadata (users, workspaces, datasets, dataset_versions, columns, jobs...)
│       │   └── migrations/        # SQL migrations do Prisma quản lý
│       └── src/
│           ├── auth/              # Register, Login, JWT, Workspace mặc định, JwtAuthGuard
│           ├── datasets/          # Upload presigned, import-api, overview, preview, column override, charts, visual-board, clean, versions, business-analysis
│           ├── storage/           # S3/MinIO & Local storage driver, presigned/local upload endpoint, ép prefix workspaces/<id>/
│           ├── python-client/     # HTTP client ký HMAC-SHA256 gọi services/analytics
│           ├── jobs/              # Dispatch job, nhận callback /internal/jobs/:id/done, SSE
│           ├── health/            # GET /health và GET /health/ready (Postgres/Redis/Storage/Python)
│           ├── common/security/   # Hàm ký & verify HMAC-SHA256 + InternalSignatureGuard
│           └── prisma/            # PrismaService dùng toàn cục
│
├── services/
│   └── analytics/                 # Python 3.12 (FastAPI + Arq Worker + Polars + DuckDB + PyArrow + fastexcel)
│       ├── pyproject.toml         # Khai báo dependencies & cấu hình pytest/ruff
│       ├── app/
│       │   ├── main.py            # FastAPI entrypoint + lifespan Redis/Storage
│       │   ├── api/               # Routers nội bộ /internal/* (health, jobs, query, charts, visual-board, business-analysis, packs, ask)
│       │   ├── workers/           # Arq worker (ping_job, ingest_job, clean_job) + callback HMAC về NestJS
│       │   ├── core/              # config, logging, security (HMAC + workspace guard), storage, redis_pool, duckdb_client
│       │   ├── contracts/         # Pydantic v2 models đồng bộ 1-1 với packages/contracts
│       │   ├── ingest/            # multi_reader.py (CSV/TSV/XLSX/JSON/JSONL/Parquet → Parquet zstd) & api_connector.py (SSRF guard)
│       │   ├── typing/            # detector.py (8 kiểu chính + 16 kiểu con Tầng 2 + 6 kiểu bộ dữ liệu Tầng 3)
│       │   ├── profiling/         # profiler.py (thống kê, missing, trùng, outlier, Sparkline → profile.json)
│       │   ├── cleaning/          # operations.py (5 thao tác làm sạch trên Polars tạo version mới)
│       │   ├── charts/            # builder.py (11 loại ChartPayload D3 + 1-pass build_visual_board)
│       │   └── packs/             # base.py + retail/business_analyst.py (KPIs, Pareto, nhịp thứ/giờ, RFM)
│       └── tests/                 # Pytest suite (16 bài test: ingest, SSRF, taxonomy, profiling, cleaning, charts, visual-board, business, security)
│
├── packages/
│   └── contracts/                 # Hợp đồng dữ liệu dùng chung (@pipeverse/contracts)
│       ├── schemas/               # JSON Schemas (profile, job, chart-spec, health)
│       └── src/index.ts           # TypeScript types export cho apps/api và apps/web
│
├── infra/
│   └── docker-compose.yml         # PostgreSQL 16 (:5433), Redis 7 (:6379), MinIO Chainguard (:9000/:9001) + minio-init
│
├── docs/
│   ├── product-spec.md            # Đặc tả sản phẩm, UC1–UC8 & trạng thái triển khai
│   ├── architecture.md            # Tài liệu kiến trúc Next.js + NestJS + Python
│   ├── visual-layer-d3.md         # Thiết kế chi tiết 11 biểu đồ D3 & VisualBoard
│   └── getting-started.md         # Tài liệu này
│
├── package.json                   # Yarn Workspaces root & scripts (lint, typecheck, test:api, build, db:*)
├── Makefile                       # Lệnh tắt cho macOS/Linux (infra-up, dev-py, dev-worker, test, build)
└── .env.example                   # Biến môi trường mẫu
```

### Quy tắc nhanh: Muốn thêm tính năng thì sửa ở đâu?

| Mục tiêu | Nơi cần sửa |
|---|---|
| Đổi cấu trúc JSON trao đổi Web ↔ Nest ↔ Python | `packages/contracts/src/index.ts`, `packages/contracts/schemas/` và `services/analytics/app/contracts/models.py` |
| Thêm/sửa bảng PostgreSQL | `apps/api/prisma/schema.prisma` → chạy `yarn db:migrate` |
| Thêm REST/SSE API cho frontend | `apps/api/src/<module>/` và `apps/web/src/lib/api.ts` |
| Thêm ingest, làm sạch, biểu đồ D3 payload, phân tích | `services/analytics/app/{ingest,typing,profiling,cleaning,charts,packs}/` |
| Thêm biểu đồ D3 hoặc giao diện tab | `apps/web/src/features/{charts,cleaning,business}/` và `apps/web/src/app/datasets/[id]/dataset-view.tsx` |

---

## 2. Yêu cầu môi trường (Prerequisites)

| Công cụ | Phiên bản yêu cầu | Ghi chú quan trọng |
|---|---|---|
| **Git** | Bản mới | Clone repo |
| **Node.js** | `>= 20.x` (khuyến nghị `22.x` hoặc `24.x`) | Chạy Next.js 16 và NestJS 11 |
| **Yarn** | `1.22.x` (Yarn Classic) | Dự án dùng Yarn Workspaces (`yarn.lock`) |
| **Python** | **`3.12.x`** (bắt buộc khuyến nghị) | Tránh Python 3.14 vì `duckdb`/`pyarrow`/`polars`/`fastexcel` có thể thiếu binary wheel |
| **Hạ tầng nền** | **Cách A (Khuyến nghị):** Docker Desktop / OrbStack / Docker Engine (Compose v2)<br>**Cách B (Không dùng Docker):** PostgreSQL 16+ và Redis 7+ cài cục bộ (`STORAGE_DRIVER=local`) | Docker chạy trọn gói Postgres (`5433`), Redis (`6379`) và MinIO S3 (`9000`/`9001`). Nếu không dùng Docker, đổi `STORAGE_DRIVER=local` trong `.env` để lưu file cục bộ |

### Cài nhanh công cụ theo hệ điều hành

#### macOS (Homebrew)
```bash
brew install node@22 yarn python@3.12
# Nếu dùng Docker (khuyến nghị):
brew install --cask docker   # hoặc orbstack
```

#### Linux (Ubuntu / Debian / WSL2)
```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt-get install -y nodejs python3.12 python3.12-venv python3-pip docker.io docker-compose-v2
sudo npm install -g yarn@1.22.22
```

#### Windows
- Khuyến nghị dùng **WSL2 (Ubuntu)** rồi làm theo hướng dẫn Linux phía trên.
- Nếu chạy trên **Windows PowerShell**: cài Node.js 22 LTS + `npm install -g yarn@1.22.22`, Python 3.12 (Add to PATH) và Docker Desktop.

---

## 3. Các bước cài đặt & khởi chạy

### Bước 1: Tạo file `.env` ở thư mục gốc
```bash
# macOS / Linux / WSL2
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

> **Các biến quan trọng trong `.env`:**
> - `POSTGRES_PORT=5433` & `DATABASE_URL`: Docker PostgreSQL mặc định ánh xạ cổng `127.0.0.1:5433` để tránh xung đột với Postgres local trên `5432`.
> - `STORAGE_DRIVER=s3` (khi chạy MinIO Docker) hoặc `local` (lưu tại `.local-storage/` khi không bật MinIO).
> - `REDIS_URL`: chuỗi kết nối Redis (`redis://127.0.0.1:6379/0`).
> - `INTERNAL_SERVICE_SECRET`: khóa bí mật HMAC-SHA256 dùng chung giữa NestJS và Python.
> - `JWT_SECRET`: khóa ký JWT cho người dùng.

---

### Bước 2: Khởi động hạ tầng (PostgreSQL, Redis, MinIO)

```bash
make infra-up
# hoặc:
docker compose --env-file .env -f infra/docker-compose.yml up -d
docker compose --env-file .env -f infra/docker-compose.yml ps
```

Các cổng dịch vụ hạ tầng:
- PostgreSQL 16: `127.0.0.1:5433`
- Redis 7: `127.0.0.1:6379`
- MinIO S3 API (`cgr.dev/chainguard/minio`): `127.0.0.1:9000` (Console UI: `http://127.0.0.1:9001`, bucket `pipeverse-data` được `minio-init` tạo tự động)

---

### Bước 3: Cài đặt dependencies & chạy Migration

#### 3.1. Node / Yarn Workspaces (`contracts`, `api`, `web`)
```bash
yarn install
yarn contracts:build
yarn db:generate
yarn db:migrate
```

> **Windows PowerShell thuần:** script `prisma:*` dùng `sh -c` để nạp `../../.env`. Copy `.env` sang `apps/api/.env` rồi chạy `yarn workspace @pipeverse/api prisma generate` và `yarn workspace @pipeverse/api prisma migrate dev`.

#### 3.2. Python Analytics Service (`services/analytics`)
- **macOS / Linux / WSL2:**
  ```bash
  cd services/analytics
  /opt/homebrew/opt/python@3.12/bin/python3.12 -m venv .venv   # hoặc: python3.12 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -e ".[dev]"
  cd ../..
  ```
- **Windows PowerShell:**
  ```powershell
  cd services\analytics
  py -3.12 -m venv .venv
  .\.venv\Scripts\python.exe -m pip install --upgrade pip
  .\.venv\Scripts\pip.exe install -e ".[dev]"
  cd ..\..
  ```

---

### Bước 4: Khởi chạy hệ thống (4 tiến trình ở 4 terminal riêng)

| Terminal | Service | Lệnh tắt (macOS / Linux) | Lệnh trực tiếp | URL / Port |
|---|---|---|---|---|
| **1** | **NestJS API** | `make dev-api` | `yarn dev:api` | `http://localhost:4000` (Swagger: `/docs`) |
| **2** | **Python FastAPI** | `make dev-py` | `cd services/analytics && .venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000` | `http://127.0.0.1:8000` (internal) |
| **3** | **Python Arq Worker** | `make dev-worker` | `cd services/analytics && .venv/bin/arq --watch app app.workers.worker.WorkerSettings` | Redis `6379` |
| **4** | **Next.js Web** | `make dev-web` | `yarn dev:web` | `http://localhost:3000` |

---

## 4. Kiểm tra hệ thống hoạt động

1. **Chạy toàn bộ kiểm thử, lint & production build:**
   ```bash
   yarn lint
   yarn test:api
   yarn typecheck
   yarn build
   cd services/analytics && .venv/bin/ruff check app tests && .venv/bin/pytest -v
   ```
2. **Trải nghiệm nhanh trên trình duyệt:**
   - Mở `http://localhost:3000/register` → tạo tài khoản mới (tự tạo Personal Workspace và quay về `/`).
   - Trên trang chủ `/`, kiểm tra thẻ **Trạng thái kết nối hạ tầng (`/health/ready`)** đảm bảo `postgres`, `redis`, `storage`, `python_analytics` đều `OK`.
   - Bấm **"Dùng thử Dataset Kinh doanh mẫu (1 click)"** (hoặc upload file `.csv`/`.tsv`/`.xlsx`/`.json`/`.parquet`, hoặc kết nối REST API) → hệ thống tự xử lý và mở `/datasets/[id]`.
   - Trải nghiệm lần lượt 5 tab: **Tổng quan**, **Cột & Kiểu dữ liệu**, **Chất lượng & Làm sạch**, **Trực quan D3.js** (Bảng Toàn cảnh 11 loại biểu đồ không filter) và **Phân tích Kinh doanh**.

---

## 5. Xử lý lỗi thường gặp (Troubleshooting)

- **Lỗi `Environment variable not found: DATABASE_URL` khi chạy Prisma:** đảm bảo đã có `.env` ở thư mục gốc (`cp .env.example .env`).
- **Lỗi xung đột cổng Postgres `5432` trên macOS:** Docker Compose đã mặc định đổi sang cổng `5433` (`POSTGRES_PORT=5433`). Đảm bảo `DATABASE_URL` trong `.env` trỏ đúng cổng `5433`.
- **Lỗi build wheel khi `pip install -e ".[dev]"`:** kiểm tra `.venv/bin/python --version` phải là **Python 3.12.x** (tránh dùng Python 3.14).
- **MinIO báo `storage: degraded`:** chạy `make infra-up` để khởi động Chainguard MinIO (`9000`/`9001`) và tạo bucket `pipeverse-data`, hoặc tạm chuyển `STORAGE_DRIVER=local` trong `.env`.
- **Worker chưa nhận code Python mới sau khi cập nhật:** khởi động lại `make dev-worker` (đã tích hợp `--watch app` để tự reload).
- **Lỗi `401 Invalid or expired internal service signature`:** kiểm tra NestJS và Python cùng đọc một giá trị `INTERNAL_SERVICE_SECRET` trong `.env`.
