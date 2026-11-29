# Pipeverse — Hợp Đồng Giao Tiếp Nội Bộ & API Contract (Module 01 ↔ Backend / AI / 3D)

Tài liệu đặc tả hợp đồng giao tiếp giữa **Module 01 (Data Engineering)** với **Backend Core**, **AI Layer (C3)** và **3D Workspace**. Toàn bộ dữ liệu được kiểm định qua **Pydantic v2 (`strict=True`)** và chuẩn hóa thời gian về **UTC ISO-8601 (`...Z`)**.

---

## 1. Entry Point Cho Backend Core (`IntegrationFacade`)

Import trực tiếp từ `app.integration`:

```python
from fastapi import Depends
from app.db import get_db_session
from app.integration import IntegrationFacade, get_integration_facade
```

### 1.1. Đồng bộ Topology & Vận hành (Dành cho `StateService` / Background Task)
- `await facade.check_orchestrator_health() -> AirflowHealthStatus`
- `await facade.sync_topology_once(only_active=True) -> TopologySnapshotDTO`
- `await facade.sync_operational_once(force_all=False) -> list[StateDeltaEventDTO]`
  - Trả về danh sách các sự kiện thay đổi trạng thái để đẩy thẳng qua `ws_hub`:
    ```json
    {
      "event_type": "TASK_INSTANCE_STATE_CHANGED",
      "dag_id": "sales_etl",
      "run_id": "manual__2026-11-29T10:00:00Z",
      "task_id": "validate_sales",
      "old_state": "running",
      "new_state": "failed",
      "try_number": 1,
      "emitted_at": "2026-11-29T10:00:08Z"
    }
    ```

### 1.2. Chuyển tiếp Lệnh Điều Khiển (Dành cho `CommandService` sau khi qua RBAC & Confirmation)
- `await facade.trigger_pipeline(dag_id, conf={"inject_error": "E-01"}) -> CommandExecutionResult`
- `await facade.set_pipeline_paused(dag_id, is_paused=True) -> CommandExecutionResult`
- `await facade.retry_task_instance(dag_id, run_id, task_id, include_downstream=True) -> CommandExecutionResult`

---

## 2. Truy Vấn Lịch Sử, Dashboard & Không Gian 3D (`ExecutionHistoryRepository`)

Gọi qua `facade.history`:

| Phương thức | Phục vụ Phân hệ | Dữ liệu trả về |
| :--- | :--- | :--- |
| `get_system_overview_metrics(session)` | `UC-01` Dashboard & AI Summary | `SystemOverviewMetricsDTO` (tổng DAG running/failed/healthy, phân bố theo 4 group, top task lỗi & chạy chậm) |
| `get_3d_workspace_topology(session, dag_id=None)` | `UC-02` 3D Workspace | `{ "dags": [...], "tasks": [...], "dependencies": [...] }` (đầy đủ `group` và cạnh xuyên lớp `dataset \| trigger \| sensor`) |
| `list_execution_history(session, ExecutionHistoryFilter(...))` | `UC-03` / `UC-05` Runs API | `(list[DagRunDTO], total_count)` hỗ trợ phân trang và lọc theo `dag_id`, `states`, khoảng thời gian |
| `get_dag_run_with_tasks(session, dag_id, run_id)` | `UC-03` Execution Details | `(DagRunDTO, list[TaskInstanceDTO])` |
| `get_dag_execution_stats(session, dag_id)` | Analytics / Reliability Card | `DagExecutionStatsDTO` (`success_rate`, `avg_task_duration_sec`, `max_task_duration_sec`) |

---

## 3. Hợp Đồng Cho AI Layer — C3 Operational Data Adapter

Tương thích trực tiếp với `BackendContextRetriever` của AI Layer:

1. **Cấu trúc đồ thị DAG**: `await facade.history.get_dag_topology_for_ai(session, dag_id)`
2. **Lịch sử các lần chạy gần nhất**: `await facade.history.get_recent_runs_for_ai(session, dag_id, limit=5)`
3. **Chi tiết Task kèm Log giới hạn (`Bounded Pull`)**:
   ```python
   detail = await facade.history.get_task_instance_detail_for_ai(
       session, dag_id="sales_etl", task_id="validate_sales", log_fetcher=facade.fetcher
   )
   ```
   Hoặc gọi trực tiếp `await facade.get_task_log(dag_id, run_id, task_id, try_number)` trả về `TaskLogPayload`:
   - `source_status`: `"SUCCESS"` | `"PARTIAL"` (đã cắt đuôi <= 512KB / 500 dòng) | `"EMPTY"` | `"UNAVAILABLE"`
   - `retrieved_at`: Chuẩn ISO-8601 UTC (`"2026-11-29T10:00:09Z"`).
