# Kiến trúc Hệ thống: Next.js + NestJS + Python Analytics Service

## 1. Nguyên tắc phân vai

| Thành phần | Vai trò | Không làm |
|---|---|---|
| **Next.js (`apps/web`)** | Giao diện: upload, tổng quan, dashboard, catalog, chat AI | Không xử lý dữ liệu nặng |
| **NestJS (`apps/api`)** | Cổng API + nghiệp vụ: auth, workspace, metadata (Prisma/PostgreSQL), phân quyền, điều phối job, lịch thu thập, chia sẻ | Không đọc nội dung dữ liệu người dùng |
| **Python service (`services/analytics`)** | Mọi thứ chạm vào nội dung dữ liệu: ingest, nhận diện kiểu, profiling, làm sạch, phân tích, domain pack, collector, AI hỏi đáp | Không quản lý user/quyền |

**Quy tắc cốt lõi:** Dữ liệu chỉ đi qua Python; NestJS chỉ giữ metadata và con trỏ object storage. Nhờ vậy NestJS nhẹ, còn phần xử lý dữ liệu nặng scale độc lập được.

---

## 2. Sơ đồ tổng thể

```text
 Browser (Next.js)
    │  REST + JWT + SSE (tiến độ job)
    ▼
 NestJS API (Prisma) ───────► PostgreSQL (metadata)
    │   │                       Redis (queue, cache)
    │   └─ presigned URL ───► Object storage (S3/MinIO)
    │                            workspaces/<id>/{raw,parquet,profiles,results}/
    │                            catalog/<source>/
    │  Signed HTTP nội bộ (+ callback)  ▲
    ▼                                   │ đọc/ghi Parquet
 Python service (FastAPI + Arq) ────────┘
    ├─ ingest, typing, profiling, cleaning
    ├─ analysis cơ bản + domain packs
    ├─ collectors (dữ liệu có sẵn)
    └─ AI layer (NL → truy vấn DuckDB read-only)
```

---

## 3. Luồng chính: Upload → Tổng quan (Phase 2+)

1. Next gọi `POST /datasets` → Nest tạo bản ghi `dataset` (trạng thái `UPLOADING`), trả **presigned URL**.
2. Browser upload thẳng lên object storage (không đi qua Nest).
3. Next gọi `POST /datasets/:id/complete` → Nest tạo `job(type=INGEST)` và gọi Python `POST /internal/jobs`.
4. Python worker (Arq): đọc file thô → chuyển sang **Parquet** → nhận diện kiểu cột → profiling → ghi `profile.json` vào storage.
5. Python gọi callback có ký HMAC `POST /internal/jobs/:id/done` (kèm đường dẫn kết quả).
6. Nest cập nhật `dataset`, `dataset_versions`, `columns`, trạng thái `job`, rồi đẩy sự kiện **SSE** cho Next.
7. Next gọi `GET /datasets/:id/overview` và vẽ trang tổng quan.

---

## 4. Quyết định kỹ thuật đã chốt (Phase 1)

- **Monorepo:** Yarn Workspaces (`apps/web`, `apps/api`, `packages/contracts`) + Python 3.12 service (`services/analytics`) + hạ tầng (`infra/`).
- **Database & ORM:** PostgreSQL 16 + Prisma ORM (13 bảng: `workspaces`, `users`, `memberships`, `datasets`, `dataset_versions`, `columns`, `jobs`, `analyses`, `dashboards`, `dashboard_items`, `catalog_sources`, `chat_threads`, `chat_messages`).
- **Async Worker:** Arq + Redis (async-native với FastAPI).
- **Bảo mật giao tiếp nội bộ (`Nest ↔ Python`):** Ký request bằng **HMAC-SHA256** (`X-Service-Timestamp` + `X-Service-Signature`, cửa sổ chống replay ±60s) kết hợp kiểm tra tiền tố `workspaces/<workspace_id>/` cho mọi thao tác storage.
- **Hợp đồng dùng chung (`packages/contracts`):** JSON Schemas cho `profile` (kèm `sparkline`), `job`, `chart-spec` (`ChartPayload` riêng), `health` đồng bộ kiểu giữa TypeScript và Pydantic v2.
- **Biểu đồ (Visual Layer với D3.js):** Python sinh **Chart Payload đã tổng hợp** (bins, quantiles, resampled points, stats, hints); Next.js dùng các module toán học của **D3.js** (`d3-scale`, `d3-array`, `d3-shape`...) kết hợp **React JSX** sở hữu DOM để dựng biểu đồ đồng nhất (xem chi tiết tại [visual-layer-d3.md](visual-layer-d3.md)).

---

## 5. Cấu trúc Monorepo

```text
repo/
  apps/
    web/               # Next.js (App Router, Tailwind, TanStack Query)
    api/               # NestJS + Prisma (PostgreSQL)
  services/
    analytics/         # FastAPI + Arq worker + DuckDB/Polars/PyArrow
  packages/
    contracts/         # JSON Schemas + TypeScript types dùng chung
  infra/
    docker-compose.yml # PostgreSQL, Redis, MinIO (+ bucket init)
  docs/
    product-spec.md    # Đặc tả sản phẩm & use cases
    architecture.md    # Tài liệu kiến trúc này
```

---

## 6. Lộ trình xây dựng

1. **Phase 1 (Hoàn thiện khung & hạ tầng):** Monorepo, Docker/local infra, Prisma schema, Auth cơ bản + Workspace, Contracts, giao tiếp ký bảo mật Nest ↔ Python, Healthcheck 3 tầng.
2. **Phase 2:** Upload (Presigned URL) → Ingest Parquet → Typing & Profiling → Callback/SSE → Trang Tổng quan (UC1–UC2).
3. **Phase 3:** Trực quan hóa đặc tính theo kiểu cột (UC3) + Chất lượng & làm sạch có version (UC4).
4. **Phase 4:** Phân tích cơ bản (UC5) + Domain Pack đầu tiên + giao diện dựng động từ danh sách Analyzer (UC7).
5. **Phase 5:** Catalog + Collector đầu tiên & ghép dữ liệu (UC6).
6. **Phase 6:** AI hỏi đáp (NL → DuckDB read-only sandbox) + xuất báo cáo & chia sẻ dashboard (UC8).
