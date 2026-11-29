# Pipeverse — 3D Data Pipeline Operations & AI Decision Support Platform

Nền tảng trực quan hóa không gian 3D và điều hành Data Pipeline không xâm lấn (**Non-intrusive Operations Overlay**) tích hợp **Apache Airflow 3.x** và **AI Copilot**.

---

## 1. Kiến trúc Hạ tầng Môi trường Chung (Module 01 — Data Engineering)

Hệ thống đóng gói theo mô hình **Modular Monolith** trên `Docker Compose`, tách biệt hoàn toàn CSDL của nền tảng Pipeverse với CSDL nội bộ của Airflow:

| Service | Container | Cổng (Host) | Vai trò |
| :--- | :--- | :--- | :--- |
| `platform-postgres` | `pipeverse-platform-db` | `5432` | PostgreSQL 16 lưu 5 bảng chuẩn hóa của Pipeverse (`dags`, `tasks`, `dag_runs`, `task_instances`, `dag_dependencies`) |
| `airflow-postgres` | `pipeverse-airflow-db` | `127.0.0.1:5433` | PostgreSQL 16 nội bộ dành riêng cho Apache Airflow 3.3 |
| `airflow-init` | `pipeverse-airflow-init` | — | Chạy `airflow db migrate` và cấp sẵn tài khoản REST API (`SimpleAuthManager`) |
| `airflow-apiserver` | `pipeverse-airflow-apiserver` | `8080` | Airflow 3.3 Web UI, REST API (`/api/v2`) & Task Execution API |
| `airflow-scheduler` | `pipeverse-airflow-scheduler` | — | Lập lịch và thực thi trực tiếp task qua `LocalExecutor` |
| `airflow-dag-processor` | `pipeverse-airflow-dag-processor` | — | Tiến trình bóc tách & parse file DAG độc lập của Airflow 3 |
| `airflow-triggerer` | `pipeverse-airflow-triggerer` | — | Xử lý deferrable sensors/operators |

---

## 2. Hướng dẫn Khởi chạy Nhanh (Quick Start)

### Bước 1: Chuẩn bị biến môi trường & Khởi động Hạ tầng Docker
```bash
cp .env.example .env
docker compose up -d --build
docker compose ps
```
- **Airflow 3 Web UI & API Docs**: `http://localhost:8080` (Swagger/OpenAPI tại `http://localhost:8080/docs`)
- **Tài khoản mặc định** (cấu hình trong `.env`):
  - Admin / Service Account: `admin` / `admin`
  - Viewer: `viewer` / `viewer`

### Bước 2: Cài đặt Môi trường Python Backend & Chạy Migration Platform DB
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -e ".[dev]"
python -m alembic upgrade head
```

### Bước 3: Chạy Kiểm chứng Airflow 3 REST API PoC
Script PoC hỗ trợ kiểm tra toàn bộ 8 luồng tích hợp REST API v2 (JWT Auth, Health Check, DAG Discovery, Task/Dependency Discovery, Trigger, Pause/Unpause, Clear/Retry, On-demand Bounded Log):
```bash
# Chạy với Airflow 3 Docker đang bật tại localhost:8080:
python scripts/poc_airflow_api.py --mode live

# Chạy chế độ giả lập độc lập (không cần bật Docker):
python scripts/poc_airflow_api.py --mode mock
```

### Bước 4: Điều khiển Bộ DAG Mẫu (35 DAGs) & Kịch bản Lỗi (E-01 .. E-04)
Hệ thống đi kèm **3 DAG cốt lõi** (`sales_etl` → `finance_report` → `reporting_dashboard`) và **32 DAG doanh nghiệp** phủ đều 4 phân lớp 3D (`ops`, `sales`, `finance`, `reporting`):
```bash
# Xem trạng thái các lỗi giả lập hiện tại:
python airflow/failure_cases/toggle_failure.py --status

# Bật lỗi E-01 (sai kiểu dữ liệu cột amount trong sales_orders.csv):
python airflow/failure_cases/toggle_failure.py --enable E-01

# Khắc phục lỗi E-01 để thực hiện Retry thành công trên giao diện:
python airflow/failure_cases/toggle_failure.py --fix E-01

# Đưa toàn bộ kịch bản về trạng thái sạch:
python airflow/failure_cases/toggle_failure.py --reset-all
```

### Bước 5: Chạy Bộ Kiểm thử Tự động (`pytest`)
```bash
cd backend
python -m pytest -v
```
