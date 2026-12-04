# Pipeverse — Data Exploration, Quality & Domain Analytics Platform

Monorepo **Next.js + NestJS (Prisma/PostgreSQL) + Python Analytics Service (FastAPI + Arq + DuckDB/Polars)** theo đặc tả tại:
- [docs/product-spec.md](docs/product-spec.md) — Đặc tả sản phẩm & use cases (UC1–UC8)
- [docs/architecture.md](docs/architecture.md) — Kiến trúc hệ thống & lộ trình
- [docs/getting-started.md](docs/getting-started.md) — Hướng dẫn cấu trúc thư mục, yêu cầu môi trường & cách khởi chạy trên macOS / Linux / Windows

## Cấu trúc dự án

- `apps/web`: Giao diện Next.js (App Router, Tailwind CSS, TanStack Query)
- `apps/api`: NestJS API gateway & business logic (Prisma/PostgreSQL, Auth/JWT, Workspace, Storage, Signed Python client, Jobs/SSE)
- `services/analytics`: Python 3.12 service (FastAPI + Arq worker + DuckDB/Polars/PyArrow + Domain Packs)
- `packages/contracts`: JSON Schemas và TypeScript types dùng chung (`@pipeverse/contracts`)
- `infra`: `docker-compose.yml` cho PostgreSQL 16, Redis 7 và MinIO (S3)

## Khởi chạy nhanh (Phase 1)

### 1. Tạo file môi trường
```bash
cp .env.example .env
```

### 2. Khởi chạy hạ tầng (Postgres, Redis, MinIO)
- **Với Docker:**
  ```bash
  docker compose -f infra/docker-compose.yml up -d
  ```
- **Hoặc dùng Homebrew cục bộ (macOS nếu chưa cài Docker):**
  Đảm bảo `postgresql` và `redis` đang chạy, cập nhật `DATABASE_URL` trong `.env` theo user Postgres cục bộ.

### 3. Cài đặt dependencies
```bash
yarn install
yarn contracts:build
yarn db:generate

cd services/analytics
/opt/homebrew/opt/python@3.12/bin/python3.12 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

### 4. Chạy migration database
```bash
yarn db:migrate
```

### 5. Khởi chạy 3 service (3 terminal riêng)
```bash
# Terminal 1: NestJS API (http://localhost:4000, Swagger: /docs)
yarn dev:api

# Terminal 2: Python FastAPI (http://127.0.0.1:8000) & Arq Worker
make dev-py
make dev-worker

# Terminal 3: Next.js Web (http://localhost:3000)
yarn dev:web
```

### 6. Kiểm tra
```bash
make test
make build
```
