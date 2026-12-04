# Hướng dẫn Cấu trúc Thư mục & Khởi chạy Dự án (Getting Started)

Tài liệu này hướng dẫn chi tiết **cấu trúc thư mục monorepo**, **yêu cầu môi trường** và **cách cài đặt/khởi chạy trên các máy khác nhau** (macOS, Linux/Ubuntu, Windows).

---

## 1. Cấu trúc thư mục Monorepo

```text
Pipeverse/
├── apps/
│   ├── web/                       # Frontend Next.js 15 (App Router, Tailwind, TanStack Query)
│   │   └── src/
│   │       ├── app/
│   │       │   ├── login/         # Trang đăng nhập
│   │       │   ├── register/      # Trang đăng ký (tự tạo personal workspace)
│   │       │   └── (dashboard)/   # Layout chính có sidebar
│   │       │       ├── projects/          # Danh sách project & Live System Connectivity
│   │       │       ├── projects/[id]/     # Chi tiết project & upload dataset
│   │       │       ├── datasets/[id]/     # 6 tab (Tổng quan | Cột & kiểu | Chất lượng | Trực quan | Phân tích | Hỏi AI)
│   │       │       ├── catalog/           # Danh mục dữ liệu có sẵn (UC6)
│   │       │       └── dashboards/[id]/   # Dashboard kéo thả & chia sẻ link
│   │       ├── lib/               # API client (api-client.ts) & JWT storage
│   │       └── providers/         # QueryClientProvider + AuthProvider
│   │
│   └── api/                       # Backend NestJS + Prisma (PostgreSQL)
│       ├── prisma/
│       │   ├── schema.prisma      # 13 bảng metadata (users, workspaces, datasets, jobs...)
│       │   └── migrations/        # SQL migrations do Prisma quản lý
│       └── src/
│           ├── auth/              # Register, Login, JWT, Workspace mặc định, JwtAuthGuard
│           ├── storage/           # S3/MinIO client, presigned URL, ép prefix workspaces/<id>/
│           ├── python-client/     # HTTP client ký HMAC-SHA256 gọi services/analytics
│           ├── jobs/              # Dispatch job, nhận callback /internal/jobs/:id/done, SSE
│           ├── health/            # GET /health và GET /health/ready (Postgres/Redis/S3/Python)
│           ├── common/security/   # Hàm ký & verify HMAC-SHA256 + InternalSignatureGuard
│           ├── prisma/            # PrismaService dùng toàn cục
│           └── modules/           # Khung module Phase 2+ (datasets, analyses, dashboards, catalog, packs, ai)
│
├── services/
│   └── analytics/                 # Python 3.12 (FastAPI + Arq Worker + DuckDB/Polars/PyArrow)
│       ├── pyproject.toml         # Khai báo dependencies & cấu hình pytest/ruff
│       ├── app/
│       │   ├── main.py            # FastAPI entrypoint + lifespan Redis/Storage
│       │   ├── api/               # Routers nội bộ /internal/* (health, jobs, packs, query, ask)
│       │   ├── workers/           # Arq worker (worker.py) + gửi callback có ký về NestJS
│       │   ├── core/              # config, logging, security (HMAC + workspace path guard), storage, duckdb_client
│       │   ├── contracts/         # Pydantic v2 models khớp 1-1 với packages/contracts
│       │   ├── ingest/            # [Phase 2] Đọc CSV/Excel/JSON → Parquet
│       │   ├── typing/            # [Phase 2] Nhận diện kiểu cột & kiểu bộ dữ liệu (UC1)
│       │   ├── profiling/         # [Phase 2] Thống kê, missing, trùng, outlier → profile.json (UC2)
│       │   ├── cleaning/          # [Phase 3] Làm sạch có tham số tạo version mới (UC4)
│       │   ├── charts/            # [Phase 3] Sinh spec biểu đồ Vega-Lite / ECharts (UC3)
│       │   ├── analysis/basic/    # [Phase 4] Kiểm định thống kê, tương quan, clustering (UC5)
│       │   ├── packs/             # [Phase 4] DomainPack/Analyzer interface (base.py) + retail/survey/timeseries (UC7)
│       │   ├── collectors/        # [Phase 5] Thu thập dữ liệu có sẵn vào catalog/ (UC6)
│       │   └── ai/                # [Phase 6] NL → truy vấn DuckDB read-only (UC8)
│       └── tests/                 # Pytest suite
│
├── packages/
│   └── contracts/                 # Hợp đồng dữ liệu dùng chung (@pipeverse/contracts)
│       ├── schemas/               # JSON Schemas (profile, job, chart-spec, health)
│       └── src/index.ts           # TypeScript types export cho apps/api và apps/web
│
├── infra/
│   └── docker-compose.yml         # PostgreSQL 16, Redis 7, MinIO S3 + minio-init tạo bucket
│
├── docs/
│   ├── product-spec.md            # Đặc tả sản phẩm, 2 nhóm người dùng, UC1–UC8, MVP
│   ├── architecture.md            # Tài liệu kiến trúc Next.js + NestJS + Python
│   └── getting-started.md         # Tài liệu này
│
├── package.json                   # Yarn Workspaces root & scripts chung
├── Makefile                       # Lệnh tắt cho macOS/Linux
└── .env.example                   # Biến môi trường mẫu
```

### Quy tắc nhanh: Muốn thêm tính năng thì sửa ở đâu?

| Mục tiêu | Nơi cần sửa |
|---|---|
| Đổi cấu trúc JSON trao đổi giữa Web ↔ Nest ↔ Python | `packages/contracts/` và `services/analytics/app/contracts/models.py` |
| Thêm/sửa bảng PostgreSQL | `apps/api/prisma/schema.prisma` → chạy `yarn db:migrate` |
| Thêm REST/SSE API cho frontend | `apps/api/src/<module>/` và `apps/web/src/lib/api-client.ts` |
| Thêm xử lý dữ liệu, biểu đồ, thống kê, domain pack | `services/analytics/app/{ingest,typing,profiling,cleaning,charts,analysis,packs}/` |
| Thêm màn hình / tab UI | `apps/web/src/app/(dashboard)/...` |

---

## 2. Yêu cầu môi trường (Prerequisites)

Để chạy được đầy đủ dự án trên bất kỳ máy nào, cần cài đặt:

| Công cụ | Phiên bản yêu cầu | Ghi chú quan trọng |
|---|---|---|
| **Git** | Bất kỳ bản mới | Clone repo |
| **Node.js** | `>= 20.x` (khuyến nghị `22.x` hoặc `24.x`) | Chạy Next.js và NestJS |
| **Yarn** | `1.22.x` (Yarn Classic) | Dự án dùng Yarn Workspaces (`yarn.lock`) |
| **Python** | **`3.12.x`** (khuyến nghị mạnh) | Tránh Python 3.14 vì `duckdb`/`pyarrow`/`polars` có thể thiếu binary wheel |
| **Hạ tầng nền** | **Cách A (Khuyến nghị):** Docker Desktop / OrbStack / Docker Engine (Compose v2)<br>**Cách B (Không dùng Docker):** PostgreSQL 16+ và Redis 7+ cài trực tiếp trên máy | Docker chạy trọn gói Postgres + Redis + MinIO S3; chạy không Docker vẫn chạy được Postgres + Redis (riêng MinIO sẽ ở trạng thái `degraded` trừ khi cài thêm MinIO local) |

### Cài nhanh công cụ theo hệ điều hành

#### macOS (Homebrew)
```bash
brew install node@22 yarn python@3.12
# Nếu muốn chạy hạ tầng bằng Docker (khuyến nghị):
brew install --cask docker   # hoặc orbstack
# Nếu KHÔNG dùng Docker, cài Postgres & Redis local:
brew install postgresql@16 redis
brew services start postgresql@16
brew services start redis
```

#### Linux (Ubuntu / Debian / WSL2)
```bash
# Node.js 22 + Yarn
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt-get install -y nodejs
sudo npm install -g yarn@1.22.22

# Python 3.12 + venv
sudo apt-get install -y python3.12 python3.12-venv python3-pip

# Docker Compose (hoặc cài postgresql + redis-server qua apt nếu không dùng Docker)
sudo apt-get install -y docker.io docker-compose-v2
```

#### Windows
- **Khuyến nghị dùng WSL2 (Ubuntu)** rồi làm theo hướng dẫn Linux phía trên (chạy mượt nhất cho Prisma, Make, Python data stack và Docker Desktop).
- Nếu chạy trực tiếp trên **Windows PowerShell**:
  1. Cài **Node.js 22 LTS** (nodejs.org) rồi chạy `npm install -g yarn@1.22.22`.
  2. Cài **Python 3.12** (python.org — nhớ tick *Add python.exe to PATH*).
  3. Cài **Docker Desktop for Windows** (bật WSL2 backend).

---

## 3. Các bước cài đặt & khởi chạy

### Bước 1: Tạo file `.env` ở thư mục gốc
```bash
# macOS / Linux / WSL2
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

> **Lưu ý các biến quan trọng trong `.env`:**
> - `DATABASE_URL`: chuỗi kết nối PostgreSQL cho NestJS/Prisma.
> - `REDIS_URL`: chuỗi kết nối Redis cho NestJS healthcheck và Python Arq worker.
> - `INTERNAL_SERVICE_SECRET`: khóa bí mật HMAC-SHA256 dùng chung giữa NestJS và Python (hai service cùng đọc file `.env` ở root).
> - `JWT_SECRET`: khóa ký JWT cho đăng nhập người dùng.

---

### Bước 2: Khởi động hạ tầng (PostgreSQL, Redis, MinIO)

#### Cách A — Dùng Docker Compose (Khuyến nghị, giống nhau trên mọi OS)
```bash
docker compose -f infra/docker-compose.yml up -d
docker compose -f infra/docker-compose.yml ps
```
Kiểm tra các cổng đã mở:
- PostgreSQL: `127.0.0.1:5432`
- Redis: `127.0.0.1:6379`
- MinIO S3 API: `127.0.0.1:9000` (Console UI: `http://127.0.0.1:9001`)

#### Cách B — Không dùng Docker (dùng PostgreSQL & Redis cài cục bộ)
1. Đảm bảo PostgreSQL (`5432`) và Redis (`6379`) đang chạy.
2. Tạo user `pipeverse` (có quyền `CREATEDB` cho Prisma shadow DB) và database `pipeverse` khớp với `.env`:
   ```bash
   psql -h 127.0.0.1 -d postgres -c "CREATE ROLE pipeverse WITH LOGIN CREATEDB PASSWORD 'pipeverse_dev_password';"
   psql -h 127.0.0.1 -d postgres -c "CREATE DATABASE pipeverse OWNER pipeverse;"
   ```
   *(Hoặc sửa `DATABASE_URL` trong `.env` sang user PostgreSQL sẵn có trên máy bạn.)*

---

### Bước 3: Cài đặt dependencies & chạy Migration

#### 3.1. Cài đặt Node / Yarn Workspaces (`contracts`, `api`, `web`)
```bash
yarn install
yarn contracts:build
yarn db:generate
yarn db:migrate
```

> **Lưu ý cho Windows PowerShell:** Script `prisma:*` trong `apps/api/package.json` dùng `sh -c` để tự load `../../.env`. Nếu chạy trên PowerShell thuần (không dùng Git Bash/WSL2), copy thêm `.env` vào `apps/api/.env` rồi chạy trực tiếp:
> ```powershell
> Copy-Item .env apps/api/.env
> yarn workspace @pipeverse/api prisma generate
> yarn workspace @pipeverse/api prisma migrate dev
> ```

#### 3.2. Cài đặt Python Analytics Service (`services/analytics`)

- **macOS / Linux / WSL2:**
  ```bash
  cd services/analytics
  python3.12 -m venv .venv
  # (Trên macOS Homebrew nếu python3.12 chưa có trong PATH: /opt/homebrew/opt/python@3.12/bin/python3.12 -m venv .venv)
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

| Terminal | Service | Lệnh chạy (macOS / Linux / WSL2) | Lệnh chạy (Windows PowerShell) | URL / Port |
|---|---|---|---|---|
| **1** | **NestJS API** | `yarn dev:api` | `yarn dev:api` | `http://localhost:4000` (Swagger: `/docs`) |
| **2** | **Python FastAPI** | `cd services/analytics && .venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000` | `cd services\analytics; .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000` | `http://127.0.0.1:8000` (internal) |
| **3** | **Python Arq Worker** | `cd services/analytics && .venv/bin/arq app.workers.worker.WorkerSettings` | `cd services\analytics; .\.venv\Scripts\arq.exe app.workers.worker.WorkerSettings` | Kết nối Redis `6379` |
| **4** | **Next.js Web** | `yarn dev:web` | `yarn dev:web` | `http://localhost:3000` |

*(Trên macOS/Linux có thể dùng lệnh tắt: `make dev-api`, `make dev-py`, `make dev-worker`, `make dev-web`.)*

---

## 4. Kiểm tra hệ thống hoạt động

1. **Chạy toàn bộ unit tests & build:**
   ```bash
   yarn test:api
   yarn typecheck
   yarn build
   cd services/analytics && .venv/bin/pytest -v && .venv/bin/ruff check app tests
   ```
2. **Kiểm tra live 3 tầng:**
   - Mở `http://localhost:4000/health/ready` → kiểm tra `postgres`, `redis`, `storage`, `python_analytics`.
   - Mở `http://localhost:3000/register` → tạo tài khoản mới → tự chuyển sang `/projects`.
   - Trên trang `/projects`, xem thẻ **Kết nối 3 tầng (Live Readiness)** và bấm **Test Ping Job (Nest → Python)** để xác nhận NestJS gửi job qua Python Arq Worker và nhận callback thành công.

---

## 5. Xử lý lỗi thường gặp khi chuyển máy (Troubleshooting)

- **Lỗi `Environment variable not found: DATABASE_URL` khi chạy Prisma:**
  Đảm bảo bạn đã tạo file `.env` ở thư mục gốc (`cp .env.example .env`). Trên Windows PowerShell thuần, copy thêm vào `apps/api/.env`.
- **Lỗi build wheel khi `pip install -e ".[dev]"` (`duckdb`, `pyarrow`, `polars`):**
  Kiểm tra version bằng `.venv/bin/python --version`. Nếu lỡ tạo `.venv` bằng Python 3.14 hoặc < 3.12, hãy xóa `services/analytics/.venv` và tạo lại đúng bằng **Python 3.12**.
- **`/health/ready` báo `storage: degraded`:**
  MinIO chưa chạy trên cổng `9000` (hoặc bucket `pipeverse-data` chưa được tạo). Chạy `docker compose -f infra/docker-compose.yml up -d` để tự tạo bucket. Các chức năng Auth, Postgres, Redis, Python Job vẫn hoạt động bình thường khi chưa bật MinIO.
- **Lỗi `401 Invalid or expired internal service signature` giữa NestJS và Python:**
  Kiểm tra hai service đang đọc cùng giá trị `INTERNAL_SERVICE_SECRET` trong `.env` và đồng hồ hệ thống không lệch quá 60 giây.
- **Lỗi xung đột cổng (`EADDRINUSE`):**
  Kiểm tra xem máy đã có Postgres (`5432`), Redis (`6379`), hoặc app khác chiếm cổng `3000`, `4000`, `8000`, `9000` hay chưa; có thể đổi port trong `.env`.
