# Pipeverse — Kiến Trúc Tổng Thể & Luồng Tích Hợp (MVP - P0)

Pipeverse được thiết kế theo mô hình **Modular Monolith** đóng gói trên `Docker Compose`, đóng vai trò lớp quan sát không gian 3D & điều hành không xâm lấn (**Non-intrusive Operations Overlay**) phía trên **Apache Airflow 3.x**.

---

## 1. Sơ Đồ Kiến Trúc Phân Tầng

```mermaid
flowchart TD
    subgraph UI["Frontend & 3D Layer (React + R3F)"]
        D2["2D Operations UI\n(Dashboard, Explorer, Log Viewer, Confirmation)"]
        D3["3D Workspace\n(Multi-layer DAGs, Cross-DAG Edges, Camera Focus)"]
        AIChat["AI Copilot Panel"]
    end

    subgraph BE["Backend Core & AI Layer (FastAPI)"]
        API["REST API & Auth RBAC\n(Viewer / Operator)"]
        WSHub["WebSocket Hub\n(StateDeltaEvent Broadcast)"]
        CmdSvc["Command Service\n(Confirmation Guard + Audit Log)"]
        AILayer["AI Layer (C1-C6)\n(Gateway, Sanitizer/Masker, LangGraph, Formatter)"]
    end

    subgraph DE["Module 01: Data Engineering Integration Layer"]
        Facade["IntegrationFacade\n(Adaptive Polling 3s/45s + StateDeltaTracker)"]
        Adapter["AirflowAdapter\n(HTTPX Async + JWT Auth + Rate Limiter + Retry)"]
        Norm["DataNormalizer & ExecutionHistoryRepository"]
        LogPull["Bounded Log Retriever\n(<= 512KB / 500 tail lines)"]
    end

    subgraph Infra["Isolated Data & Execution Infrastructure"]
        PG[("Platform PostgreSQL 16\n(5 Normalized Tables)")]
        AF["Apache Airflow 3.3\n(API Server v2 + Scheduler LocalExecutor + DAG Processor)"]
        AFDB[("Airflow Internal PostgreSQL 16")]
    end

    D2 & D3 & AIChat <-->|REST + WebSocket| API & WSHub
    API --> Facade
    CmdSvc --> Facade
    AILayer -->|Read Topology & History| Norm
    AILayer -->|On-Demand Log C3| LogPull
    Facade --> Adapter & Norm & LogPull
    Facade -->|Delta Events| WSHub
    Norm <-->|SQLAlchemy Async| PG
    Adapter & LogPull <-->|REST API /api/v2 + JWT| AF
    AF <--> AFDB
```

---

## 2. Ranh Giới Trách Nhiệm Giữa Các Phân Hệ

1. **Apache Airflow 3.x (`airflow/`)**:
   - Nguồn sự thật thực thi (*Source of Truth*) duy nhất.
   - Chạy bộ 35 DAGs mẫu (`sales_etl`, `finance_report`, `reporting_dashboard` + 32 DAGs thuộc 4 nhóm `ops`, `sales`, `finance`, `reporting`).
2. **Module 01 — Integration & Platform DB (`backend/app/integration/`, `models/`, `migrations/`)**:
   - Chủ động kéo metadata tĩnh & trạng thái vận hành động theo chu kỳ phân tầng (`3s` cho DAG active, `45s` cho DAG tĩnh).
   - Chuẩn hóa dữ liệu vào 5 bảng PostgreSQL, tính toán `StateDeltaEventDTO` khi có chuyển đổi trạng thái và đọc log giới hạn dung lượng theo yêu cầu.
3. **Backend Core (`backend/app/api/`, `services/`)**:
   - Quản lý phiên đăng nhập, kiểm tra quyền `Viewer` / `Operator`, yêu cầu xác nhận trước mọi lệnh tác động, ghi `AuditLog` và phát sóng `StateDeltaEventDTO` qua WebSocket.
4. **AI Layer (`backend/app/ai/`)**:
   - Chỉ đọc dữ liệu qua `ExecutionHistoryRepository` và `get_task_log()`; che thông tin nhạy cảm (`[REDACTED]`), sinh chẩn đoán kèm bằng chứng log và đề xuất hành động có kiểm soát (*Human-in-the-loop*).
