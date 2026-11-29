# Pipeverse — Technical Decisions & Airflow 3.x REST API PoC Log

Tài liệu này ghi nhận các quyết định kiến trúc cốt lõi và kết quả thực nghiệm **PoC tích hợp Apache Airflow 3.x REST API** (giải quyết rủi ro `R-01` trong MGT-01).

---

## 1. Bảng Chốt Quyết Định Kỹ Thuật (Module 01 — Data Engineering)

| Mã | Hạng mục | Quyết định chốt | Lý do & Hệ quả triển khai |
| :--- | :--- | :--- | :--- |
| **DEC-01** | Phiên bản Airflow & Executor | **Apache Airflow `3.3.0-python3.11`** + **`LocalExecutor`** | Không cần Redis/Celery Worker cồng kềnh cho quy mô 20–50 DAGs MVP; tách riêng `api-server` và `dag-processor` theo chuẩn Airflow 3. |
| **DEC-02** | Phiên bản REST API | **`/api/v2`** (FastAPI core của Airflow 3) | Airflow 3 thay thế `/api/v1` (Connexion) bằng `/api/v2`. `AirflowAdapter` cấu hình mặc định `v2` và giữ fallback cho health check. |
| **DEC-03** | Xác thực Service Account | **`SimpleAuthManager` + JWT Bearer Token (`POST /auth/token`)** | Airflow 3 dùng JWT cho REST API v2. `airflow-init` tự sinh `/opt/airflow/config/passwords.json` tĩnh từ `.env` và đồng bộ `AIRFLOW__API_AUTH__JWT_SECRET` giữa mọi container. `AirflowAdapter` tự cache JWT và refresh khi gặp `401`. |
| **DEC-04** | Trường thời gian chạy DAG | Dùng **`logical_date`** (UTC ISO-8601) thay cho `execution_date` | Airflow 3 loại bỏ khái niệm `execution_date` cũ trong API v2 (`POST /dagRuns` và `GET /dagRuns` đều dùng `logical_date`). Adapter vẫn có fallback đọc `execution_date` nếu gặp payload cũ. |
| **DEC-05** | Cô lập Cơ sở dữ liệu | **2 PostgreSQL 16 riêng biệt** (`platform-postgres:5432` & `airflow-postgres:5433`) | Đảm bảo nguyên tắc *Non-intrusive Overlay*: Pipeverse tuyệt đối không truy vấn trực tiếp vào DB nội bộ của Airflow. |
| **DEC-06** | Thu thập Cross-DAG Dependency | Kết hợp **`GET /api/v2/dagDependencies`** + **Task Operator Metadata** | Giải mã đồ thị 2-chặng (`dag -> dataset/asset -> dag` thành `type='dataset'`) đồng thời quét `trigger_dag_id` (`type='trigger'`) và `external_dag_id` (`type='sensor'`) để 3D Workspace không bỏ sót bất kỳ cạnh xuyên tầng nào. |
| **DEC-07** | Cơ chế Retry Task lỗi | Thực hiện qua **`POST /api/v2/dags/{dag_id}/clearTaskInstances`** | Trong Airflow, "Retry" một task đã `failed` được thực hiện chuẩn xác nhất bằng cách *Clear* task instance đó (kèm tùy chọn `include_downstream=true`) để Scheduler chạy lại. |
| **DEC-08** | Giới hạn "Stop Execution" | **Xếp vào P1 (Ngoài MVP P0)** | REST API của Airflow trên `LocalExecutor` không hỗ trợ ngắt tiến trình OS tức thời một cách an toàn mà chỉ đổi trạng thái DB. MVP P0 tập trung vào `Trigger`, `Pause/Unpause` và `Retry/Clear`. |
| **DEC-09** | Đọc Log thực thi (Log Retrieval) | **On-Demand Bounded Pull (`<= 512KB`, `<= 500 dòng cuối`)** | Không lưu `raw_log` vào PostgreSQL. Đọc theo luồng giới hạn bộ nhớ, cắt giữ phần đuôi chứa Python Traceback và gán nhãn `source_status` (`SUCCESS \| PARTIAL \| EMPTY \| UNAVAILABLE`) cho AI Layer (C3). |

---

## 2. Ma Trận Xác Minh Endpoint Trong Airflow 3.x REST API PoC

Được kiểm chứng tự động qua script `scripts/poc_airflow_api.py` và `AirflowAdapter`:

| STT | Nghiệp vụ | HTTP Endpoint (Airflow 3 API v2) | Hàm trong `AirflowAdapter` | Kết quả xác minh |
| :---: | :--- | :--- | :--- | :--- |
| 1 | Lấy JWT Token | `POST /auth/token` | `_acquire_auth_headers()` | Trả `access_token`, gắn header `Authorization: Bearer <token>` |
| 2 | Health Check | `GET /api/v2/monitor/health` | `check_health()` | Đo `latency_ms`, kiểm tra trạng thái `metadatabase` & `scheduler` |
| 3 | DAG Discovery | `GET /api/v2/dags?limit=100&offset=0` | `fetch_dags()` | Tự động phân trang, chuẩn hóa `tags` → `group` (`ops/sales/finance/reporting`) |
| 4 | Task Discovery | `GET /api/v2/dags/{dag_id}/details` & `/tasks` | `fetch_serialized_dag_tasks()` | Lấy `_task_type`/`operator_name`, `downstream_task_ids`, tự tính `upstream_tasks` |
| 5 | Cross-DAG Discovery | `GET /api/v2/dagDependencies` | `fetch_dag_dependencies()` | Bóc tách đủ 3 loại cạnh: `dataset`, `trigger`, `sensor` |
| 6 | Trigger Pipeline | `POST /api/v2/dags/{dag_id}/dagRuns` | `trigger_dag()` | Truyền `logical_date` (UTC) và `conf` (vd `{"inject_error": "E-01"}`) |
| 7 | Pause / Unpause | `PATCH /api/v2/dags/{dag_id}` | `pause_dag()` | Cập nhật `{"is_paused": true/false}` |
| 8 | Retry / Clear Task | `POST /api/v2/dags/{dag_id}/clearTaskInstances` | `clear_task_instance()` | Clear task lỗi theo `dag_run_id` & `task_ids` để Scheduler thực thi lại |
| 9 | On-Demand Task Log | `GET /api/v2/dags/{dag_id}/dagRuns/{run_id}/taskInstances/{task_id}/logs/{try}` | `get_task_log()` | Giải mã cả JSON structured log của Airflow 3 lẫn plain text, giới hạn 512KB |
