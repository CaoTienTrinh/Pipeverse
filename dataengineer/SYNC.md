# Pipeverse Data Engineer — Chuẩn hóa Sync Đa Máy

Tài liệu duy nhất hướng dẫn đồng bộ toàn bộ 3 tầng của `dataengineer/` khi phát triển trên nhiều máy:
1. **Prefect Deployments** (qua `prefect.yaml` + Git).
2. **MinIO Object Storage & Git Commit Versioning** (qua `DVC`).
3. **DuckDB Warehouse (`storage/warehouse.duckdb`)** (qua `CHECKPOINT` + Snapshot / Rebuild / DVC).

> **Chưa chạy stack?** Xem hướng dẫn khởi chạy Full Service tại [README.md](./README.md).

---

## 1. Cấu hình Remote MinIO dùng chung (làm 1 lần duy nhất)

Để **Máy B** kéo được dữ liệu từ **Máy A**, endpoint MinIO phải truy cập được từ cả 2 máy (chọn 1 trong 3: **Tailscale IP**, **VPS/NAS**, hoặc **Cloudflare R2 / S3**).

```bash
cd dataengineer

# 1. Cập nhật endpoint chung (lưu trong .dvc/config -> commit lên Git)
poetry run dvc remote modify minio endpointurl http://<SHARED_MINIO_HOST>:9100

# 2. Khai báo credentials cục bộ trên TỪNG máy (lưu trong .dvc/config.local -> KHÔNG commit lên Git)
poetry run dvc remote modify --local minio access_key_id minioadmin
poetry run dvc remote modify --local minio secret_access_key minioadmin
```

---

## 2. Quy trình chuẩn trên Máy A (Đẩy lên sau khi làm xong)

### Bước 1: Sync DuckDB Warehouse & gắn dữ liệu vào Git Commit (DVC)
Script tự động chạy `CHECKPOINT` xả WAL trước khi đóng gói để tránh hỏng file `.duckdb`:
```bash
cd dataengineer

# Cách A — Gắn chặt warehouse.duckdb với Git commit bằng DVC (khuyến nghị)
./scripts/sync_duckdb.sh dvc-push
git add storage/warehouse.duckdb.dvc storage/.gitignore .dvc/config prefect.yaml
git commit -m "data: sync warehouse.duckdb & prefect deployments"
git push

# Cách B — Đẩy nhanh snapshot trực tiếp lên MinIO (không cần tạo commit DVC)
./scripts/sync_duckdb.sh push
# Hoặc chạy qua Docker (không cần Poetry trên host):
docker compose --profile sync run --rm duckdb-sync push
```

---

## 3. Quy trình chuẩn trên Máy B (Kéo toàn bộ về máy mới)

```bash
# 1. Kéo code, prefect.yaml và con trỏ .dvc mới nhất
git pull

# 2. Khởi chạy stack & cài môi trường
cd dataengineer
poetry install
docker compose up -d --build

# 3. Kéo dữ liệu thật từ MinIO khớp chính xác với Git commit hiện tại
./scripts/sync_duckdb.sh dvc-pull
# (Hoặc nếu Máy A đẩy bằng Cách B snapshot: ./scripts/sync_duckdb.sh pull)

# 4. Đồng bộ toàn bộ Prefect Deployments & lịch chạy từ prefect.yaml
poetry run prefect deploy --all
# (Hoặc trong Docker: docker compose exec fastapi prefect deploy --all)
```

---

## 4. Bảng tra cứu nhanh các chế độ Sync

| Thành phần | Chế độ | Lệnh thực hiện | Khi nào dùng |
|---|---|---|---|
| **Prefect Deployments** | Deployment-as-Code | `poetry run prefect deploy --all` | Luôn dùng sau `git pull` (không sync `prefect.db`) |
| **DuckDB + Git Commit** | DVC Push / Pull | `./scripts/sync_duckdb.sh dvc-push`<br>`./scripts/sync_duckdb.sh dvc-pull` | Gắn phiên bản dữ liệu với đúng commit Git |
| **DuckDB Quay về commit cũ** | DVC Checkout | `git checkout <hash> && poetry run dvc checkout` | Rollback dữ liệu về trạng thái của commit trước |
| **DuckDB Snapshot nhanh** | MinIO Push / Pull | `./scripts/sync_duckdb.sh push`<br>`./scripts/sync_duckdb.sh pull` | 1 người đổi qua lại giữa 2 máy nhanh (có `CHECKPOINT` + atomic swap) |
| **DuckDB Đa máy không xung đột** | Rebuild từ Parquet | `./scripts/sync_duckdb.sh rebuild`<br>hoặc `POST /warehouse/sync/rebuild` | Nhiều máy cùng nạp các bảng khác nhau lên MinIO |
| **Sync qua FastAPI** | HTTP Webhook | `POST /warehouse/sync/{push,pull,rebuild}` (header `X-Webhook-Secret`) | Kích hoạt đồng bộ tự động từ CI/CD hoặc bên ngoài |
