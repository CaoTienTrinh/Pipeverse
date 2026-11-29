# Pipeverse Platform Database Schema (Module 01)

CSDL nền tảng của **Pipeverse** sử dụng **PostgreSQL 16** (tách biệt hoàn toàn với CSDL nội bộ của Apache Airflow 3.x), quản lý qua **SQLAlchemy 2.0 (Async)** và **Alembic**.

## Nguyên tắc thiết kế cốt lõi

1. **Tách bạch Metadata tĩnh & Operational động:**
   - Bảng `tasks` chỉ lưu cấu trúc đồ thị tĩnh (`operator_type`, `upstream_tasks`, `downstream_tasks`, `metadata`), **không lưu trạng thái thực thi (`state`)**.
   - Trạng thái thực thi nằm hoàn toàn ở `dag_runs` và `task_instances` gắn theo từng `(dag_id, run_id)`.
2. **Không lưu log thô (`raw_log`):**
   - `task_instances` chỉ lưu `log_reference` (đường dẫn URI/endpoint tham chiếu). Nội dung log được kéo theo yêu cầu (*on-demand bounded pull*) qua `AirflowAdapter.get_task_log()`.
3. **Chuẩn hóa thời gian:**
   - Mọi trường thời gian sử dụng `TIMESTAMP WITH TIME ZONE` và chuẩn hóa về **UTC (ISO-8601)**.
   - Sử dụng `logical_date` theo chuẩn Apache Airflow 3.x (thay cho `execution_date`).

---

## Sơ đồ Thực thể Liên kết (ERD)

```mermaid
erDiagram
    dags ||--o{ tasks : "contains"
    dags ||--o{ dag_runs : "executes"
    dag_runs ||--o{ task_instances : "tracks"
    dags ||--o{ dag_dependencies : "source / target"

    dags {
        varchar dag_id PK
        text description
        boolean is_paused
        varchar schedule
        jsonb tags
        varchar owner
        varchar group "Indexed (sales|finance|reporting|ops)"
        timestamptz last_run
        timestamptz next_run
        timestamptz updated_at
    }

    tasks {
        varchar dag_id PK, FK
        varchar task_id PK
        varchar operator_type
        jsonb upstream_tasks
        jsonb downstream_tasks
        jsonb metadata
    }

    dag_runs {
        varchar dag_id PK, FK
        varchar run_id PK
        varchar state "Indexed"
        timestamptz logical_date "Indexed"
        timestamptz start_date
        timestamptz end_date
        jsonb conf
        varchar triggered_by
    }

    task_instances {
        varchar dag_id PK, FK
        varchar run_id PK, FK
        varchar task_id PK
        varchar state
        timestamptz start_date
        timestamptz end_date
        float duration
        integer try_number
        varchar log_reference
    }

    dag_dependencies {
        integer id PK
        varchar source_dag_id "Indexed"
        varchar target_dag_id "Indexed"
        varchar type "dataset | trigger | sensor"
        varchar via
    }
```

---

## Danh mục Index & Ràng buộc

| Bảng | Khóa chính (PK) | Khóa ngoại / Ràng buộc | Indexes |
| :--- | :--- | :--- | :--- |
| `dags` | `(dag_id)` | — | `ix_dags_group (group)` |
| `tasks` | `(dag_id, task_id)` | `dag_id -> dags.dag_id (CASCADE)` | PK Index |
| `dag_runs` | `(dag_id, run_id)` | `dag_id -> dags.dag_id (CASCADE)` | `ix_dag_runs_state`, `ix_dag_runs_dag_id_state`, `ix_dag_runs_logical_date` |
| `task_instances` | `(dag_id, run_id, task_id)` | `(dag_id, run_id) -> dag_runs (CASCADE)` | `ix_task_instances_dag_id_run_id`, `ix_task_instances_dag_id_state` |
| `dag_dependencies` | `(id)` | `CHECK (type IN ('dataset','trigger','sensor'))`, `UNIQUE (source_dag_id, target_dag_id, type, via)` | `ix_dag_dependencies_source_dag_id`, `ix_dag_dependencies_target_dag_id`, `ix_dag_dependencies_source_target` |
