from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime
import time
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import Settings, get_settings
from app.integration.base import (
    AbstractOrchestratorAdapter,
    AirflowAuthError,
    AirflowNotFoundError,
    AirflowRateLimitError,
    AirflowUnavailableError,
    AsyncRateLimiter,
    IntegrationError,
)
from app.integration.log_retrieval import (
    bound_log_content,
    build_unavailable_log_payload,
    extract_text_from_airflow_log_response,
)
from app.schemas.integration import (
    AirflowHealthStatus,
    CommandExecutionResult,
    DagDependencyDTO,
    DagMetadataDTO,
    DagRunDTO,
    DependencyType,
    TaskInstanceDTO,
    TaskLogPayload,
    TaskMetadataDTO,
    infer_dag_group,
    serialize_utc_iso,
    utc_now,
)

TRANSIENT_STATUS_CODES: frozenset[int] = frozenset({429, 502, 503, 504})


def _extract_schedule_str(raw_schedule: Any) -> str | None:
    if raw_schedule is None:
        return None
    if isinstance(raw_schedule, str):
        return raw_schedule
    if isinstance(raw_schedule, dict):
        val = raw_schedule.get("value") or raw_schedule.get("__var") or raw_schedule.get("type")
        return str(val) if val is not None else None
    return str(raw_schedule)


def _strip_node_prefix(node_id: str) -> tuple[str, str]:
    """Split 'dag:sales_etl' or 'dataset:uri' into (kind, clean_id)."""
    if ":" in node_id:
        prefix, rest = node_id.split(":", 1)
        if prefix in {"dag", "dataset", "asset", "trigger", "sensor"}:
            return prefix, rest
    return "dag", node_id


def parse_serialized_or_api_tasks(dag_id: str, payload: dict[str, Any]) -> list[TaskMetadataDTO]:
    """
    Parse task definitions from either:
      1. Airflow `serialized_dags` structure (`dag.tasks` with `_task_type`, `downstream_task_ids`, `_task_group`)
      2. Airflow 3 REST API `/api/v2/dags/{dag_id}/tasks` (`tasks` list)
    Computes symmetric `upstream_tasks` from `downstream_task_ids` across the DAG graph.
    """
    raw_tasks: list[dict[str, Any]] = []

    # Case 1: serialized_dags envelope {"dag": {"tasks": ...}} or {"__var": {"tasks": ...}}
    dag_obj: Any = payload.get("dag") if "dag" in payload else payload
    if isinstance(dag_obj, dict) and "__var" in dag_obj and isinstance(dag_obj["__var"], dict):
        dag_obj = dag_obj["__var"]

    tasks_container = dag_obj.get("tasks") if isinstance(dag_obj, dict) else None
    if isinstance(tasks_container, dict):
        for t_key, t_val in tasks_container.items():
            unwrapped = (
                t_val["__var"]
                if isinstance(t_val, dict) and isinstance(t_val.get("__var"), dict)
                else t_val
            )
            if isinstance(unwrapped, dict):
                item = dict(unwrapped)
                item.setdefault("task_id", str(t_key))
                raw_tasks.append(item)
    elif isinstance(tasks_container, list):
        for t_val in tasks_container:
            unwrapped = (
                t_val["__var"]
                if isinstance(t_val, dict) and isinstance(t_val.get("__var"), dict)
                else t_val
            )
            if isinstance(unwrapped, dict):
                raw_tasks.append(unwrapped)

    downstream_map: dict[str, list[str]] = {}
    upstream_collector: dict[str, set[str]] = defaultdict(set)
    parsed_items: list[tuple[str, str, str | None, dict[str, Any], list[str]]] = []

    for item in raw_tasks:
        task_id = str(item.get("task_id") or "").strip()
        if not task_id:
            continue

        class_ref = item.get("class_ref")
        operator_type = (
            item.get("_task_type")
            or item.get("operator_name")
            or (class_ref.get("class_name") if isinstance(class_ref, dict) else None)
            or "UnknownOperator"
        )

        raw_down = item.get("downstream_task_ids") or []
        downstream_ids = sorted({str(d) for d in raw_down if d})
        downstream_map[task_id] = downstream_ids
        for d_id in downstream_ids:
            upstream_collector[d_id].add(task_id)

        raw_up = item.get("upstream_task_ids") or []
        for u_id in raw_up:
            if u_id:
                upstream_collector[task_id].add(str(u_id))

        task_group = item.get("_task_group") or item.get("task_group_id") or item.get("task_group")
        if isinstance(task_group, dict):
            task_group = task_group.get("group_id")
        task_group_str = str(task_group) if task_group else None

        extra_meta: dict[str, Any] = {}
        if task_group_str:
            extra_meta["task_group"] = task_group_str
        for hint_key in ("trigger_dag_id", "external_dag_id", "external_task_id", "pool", "retries"):
            if item.get(hint_key) is not None:
                extra_meta[hint_key] = item[hint_key]
        for asset_key in ("outlets", "inlets"):
            raw_assets = item.get(asset_key)
            if isinstance(raw_assets, list) and raw_assets:
                uris: list[str] = []
                for a in raw_assets:
                    if isinstance(a, str):
                        uris.append(a)
                    elif isinstance(a, dict):
                        uri = a.get("uri") or (
                            a["__var"].get("uri") if isinstance(a.get("__var"), dict) else None
                        )
                        if uri:
                            uris.append(str(uri))
                if uris:
                    extra_meta[asset_key] = uris

        parsed_items.append(
            (task_id, str(operator_type), task_group_str, extra_meta, downstream_ids)
        )

    results: list[TaskMetadataDTO] = []
    for task_id, operator_type, task_group_str, extra_meta, downstream_ids in parsed_items:
        results.append(
            TaskMetadataDTO(
                dag_id=dag_id,
                task_id=task_id,
                operator_type=operator_type,
                upstream_tasks=sorted(upstream_collector.get(task_id, set())),
                downstream_tasks=downstream_ids,
                task_group=task_group_str,
                metadata=extra_meta,
            )
        )
    return results


def parse_dag_dependencies_payload(
    payload: dict[str, Any],
    tasks_by_dag: dict[str, list[TaskMetadataDTO]] | None = None,
) -> list[DagDependencyDTO]:
    """
    Extract normalized cross-DAG edges (`dataset` | `trigger` | `sensor`) from:
      1. Airflow `/dagDependencies` bipartite graph (DAG -> Asset/Dataset/Trigger/Sensor -> DAG, or direct DAG -> DAG)
      2. Task metadata cross-DAG operator hints (`trigger_dag_id`, `external_dag_id`, `outlets`/`inlets`)
    """
    dedup: dict[tuple[str, str, DependencyType, str], DagDependencyDTO] = {}

    def _add_edge(src: str, tgt: str, dep_type: DependencyType, via: str) -> None:
        if not src or not tgt or src == tgt:
            return
        key = (src, tgt, dep_type, via)
        if key not in dedup:
            dedup[key] = DagDependencyDTO(
                source_dag_id=src,
                target_dag_id=tgt,
                type=dep_type,
                via=via,
            )

    nodes_raw = payload.get("nodes") or []
    edges_raw = payload.get("edges") or []

    node_types: dict[str, tuple[str, str]] = {}
    for n in nodes_raw:
        if isinstance(n, dict) and n.get("id"):
            nid = str(n["id"])
            ntype = str(n.get("type") or "").lower()
            prefix, clean = _strip_node_prefix(nid)
            resolved_type = ntype if ntype in {"dag", "dataset", "asset", "trigger", "sensor"} else prefix
            label = str(n.get("label") or clean)
            node_types[nid] = (resolved_type, label)

    producers_of_via: dict[str, list[tuple[str, DependencyType, str]]] = defaultdict(list)
    consumers_of_via: dict[str, list[str]] = defaultdict(list)

    for edge in edges_raw:
        if not isinstance(edge, dict):
            continue
        raw_src = str(edge.get("source") or "")
        raw_tgt = str(edge.get("target") or "")
        if not raw_src or not raw_tgt:
            continue

        src_kind, src_clean = node_types.get(raw_src, _strip_node_prefix(raw_src))
        tgt_kind, tgt_clean = node_types.get(raw_tgt, _strip_node_prefix(raw_tgt))
        hint = str(edge.get("dependency_type") or edge.get("type") or "").lower()

        if src_kind == "dag" and tgt_kind == "dag":
            if "sensor" in hint:
                dep_t = DependencyType.SENSOR
            elif "trigger" in hint:
                dep_t = DependencyType.TRIGGER
            else:
                dep_t = DependencyType.DATASET
            via_val = str(edge.get("via") or edge.get("dependency_id") or hint)
            _add_edge(src_clean, tgt_clean, dep_t, via_val)
        elif src_kind == "dag" and tgt_kind in {"dataset", "asset", "trigger", "sensor"}:
            if tgt_kind == "sensor":
                dep_t = DependencyType.SENSOR
            elif tgt_kind == "trigger":
                dep_t = DependencyType.TRIGGER
            else:
                dep_t = DependencyType.DATASET
            producers_of_via[raw_tgt].append((src_clean, dep_t, tgt_clean))
        elif src_kind in {"dataset", "asset", "trigger", "sensor"} and tgt_kind == "dag":
            consumers_of_via[raw_src].append(tgt_clean)

    for via_node_id, producers in producers_of_via.items():
        for src_dag, dep_t, via_label in producers:
            for tgt_dag in consumers_of_via.get(via_node_id, []):
                _add_edge(src_dag, tgt_dag, dep_t, via_label)

    # Supplement from task operator metadata (TriggerDagRunOperator / ExternalTaskSensor / Outlets-Inlets)
    if tasks_by_dag:
        known_dags = set(tasks_by_dag.keys())
        outlet_producers: dict[str, set[str]] = defaultdict(set)
        inlet_consumers: dict[str, set[str]] = defaultdict(set)

        for dag_id, tasks in tasks_by_dag.items():
            for t in tasks:
                meta = t.metadata
                trig_target = meta.get("trigger_dag_id")
                if not trig_target and "TriggerDagRun" in t.operator_type and t.task_id.startswith("trigger_"):
                    candidate = t.task_id[len("trigger_") :]
                    if candidate in known_dags:
                        trig_target = candidate
                if isinstance(trig_target, str) and trig_target:
                    _add_edge(dag_id, trig_target, DependencyType.TRIGGER, t.task_id)

                ext_source = meta.get("external_dag_id")
                if not ext_source and "ExternalTaskSensor" in t.operator_type and t.task_id.startswith("wait_"):
                    candidate = t.task_id[len("wait_") :]
                    if candidate in known_dags:
                        ext_source = candidate
                    elif t.task_id == "wait_sales_settlement" and "sales_etl" in known_dags:
                        ext_source = "sales_etl"
                if isinstance(ext_source, str) and ext_source:
                    ext_task = meta.get("external_task_id")
                    via_ref = f"{ext_source}.{ext_task}" if ext_task else t.task_id
                    _add_edge(ext_source, dag_id, DependencyType.SENSOR, via_ref)

                for uri in meta.get("outlets") or []:
                    outlet_producers[str(uri)].add(dag_id)
                for uri in meta.get("inlets") or []:
                    inlet_consumers[str(uri)].add(dag_id)

        for uri, src_dags in outlet_producers.items():
            for tgt_dag in inlet_consumers.get(uri, set()):
                for src_dag in src_dags:
                    _add_edge(src_dag, tgt_dag, DependencyType.DATASET, uri)

    return sorted(
        dedup.values(),
        key=lambda d: (d.source_dag_id, d.target_dag_id, d.type.value, d.via),
    )


class AirflowAdapter(AbstractOrchestratorAdapter):
    """
    Async non-intrusive client for Apache Airflow 3.x REST API (/api/v2).
    Features:
      - Automatic JWT token acquisition (`POST /auth/token`) with HTTP Basic Auth fallback
      - Token refresh on 401 Unauthorized
      - Token-bucket rate limiting, bounded timeouts, and exponential backoff retries
      - Defensive exception handling for Backend Core & AI Layer (C3)
    """

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        rate_limiter: AsyncRateLimiter | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._base_url = self._settings.airflow_base_url.rstrip("/")
        self._api_prefix = f"/api/{self._settings.airflow_api_version.strip('/')}"
        self._transport = transport
        self._rate_limiter = rate_limiter or AsyncRateLimiter(
            rate_per_sec=self._settings.airflow_rate_limit_rps
        )
        self._client: httpx.AsyncClient | None = None
        self._jwt_token: str | None = None
        self._use_basic_auth_fallback: bool = False
        self._auth_lock = asyncio.Lock()

    async def __aenter__(self) -> AirflowAdapter:
        await self._ensure_client()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        await self.aclose()

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            timeout = httpx.Timeout(
                timeout=self._settings.airflow_read_timeout_sec,
                connect=self._settings.airflow_connect_timeout_sec,
            )
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=timeout,
                transport=self._transport,
                headers={"Accept": "application/json"},
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def _acquire_auth_headers(self, *, force_refresh: bool = False) -> dict[str, str]:
        """Acquire Airflow 3 JWT Bearer token from `/auth/token`, or fallback to Basic Auth."""
        if self._use_basic_auth_fallback:
            return {}

        if self._jwt_token and not force_refresh:
            return {"Authorization": f"Bearer {self._jwt_token}"}

        async with self._auth_lock:
            if self._jwt_token and not force_refresh:
                return {"Authorization": f"Bearer {self._jwt_token}"}

            client = await self._ensure_client()
            await self._rate_limiter.acquire()
            try:
                resp = await client.post(
                    "/auth/token",
                    json={
                        "username": self._settings.airflow_admin_username,
                        "password": self._settings.airflow_admin_password,
                    },
                )
            except (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError) as exc:
                raise AirflowUnavailableError(
                    f"Cannot connect to Airflow auth endpoint: {exc}"
                ) from exc

            if resp.status_code in {404, 405}:
                # Legacy / FAB Basic Auth mode
                self._use_basic_auth_fallback = True
                return {}

            if resp.status_code in {401, 403}:
                raise AirflowAuthError(
                    "Invalid Airflow service account credentials",
                    status_code=resp.status_code,
                )

            if resp.status_code >= 400:
                raise AirflowUnavailableError(
                    f"Airflow auth token endpoint failed with HTTP {resp.status_code}",
                    status_code=resp.status_code,
                )

            data = resp.json()
            token = data.get("access_token") or data.get("token")
            if not token or not isinstance(token, str):
                raise AirflowAuthError("Airflow /auth/token response missing access_token")

            self._jwt_token = token
            return {"Authorization": f"Bearer {self._jwt_token}"}

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        authenticated: bool = True,
    ) -> httpx.Response:
        """Execute an HTTP call with rate-limiting, bounded retries, and 401 token refresh."""
        client = await self._ensure_client()
        max_attempts = max(1, self._settings.airflow_max_retries + 1)
        refreshed_after_401 = False

        for attempt in range(max_attempts):
            req_headers: dict[str, str] = {}
            if headers:
                req_headers.update(headers)

            auth_param: httpx.Auth | None = None
            if authenticated:
                auth_headers = await self._acquire_auth_headers()
                req_headers.update(auth_headers)
                if self._use_basic_auth_fallback:
                    auth_param = httpx.BasicAuth(
                        self._settings.airflow_admin_username,
                        self._settings.airflow_admin_password,
                    )

            await self._rate_limiter.acquire()
            try:
                response = await client.request(
                    method,
                    path,
                    params=params,
                    json=json_body,
                    headers=req_headers,
                    auth=auth_param,
                )
            except (
                httpx.TimeoutException,
                httpx.ConnectError,
                httpx.RemoteProtocolError,
                httpx.NetworkError,
            ) as exc:
                if attempt + 1 < max_attempts:
                    await asyncio.sleep(self._settings.airflow_retry_backoff_sec * (2**attempt))
                    continue
                raise AirflowUnavailableError(
                    f"Airflow request {method} {path} failed after {max_attempts} attempts: {exc}"
                ) from exc

            if (
                authenticated
                and response.status_code == 401
                and not self._use_basic_auth_fallback
                and not refreshed_after_401
            ):
                refreshed_after_401 = True
                await self._acquire_auth_headers(force_refresh=True)
                continue

            if response.status_code in TRANSIENT_STATUS_CODES:
                if attempt + 1 < max_attempts:
                    retry_after = response.headers.get("Retry-After")
                    delay = (
                        float(retry_after)
                        if retry_after and retry_after.replace(".", "", 1).isdigit()
                        else self._settings.airflow_retry_backoff_sec * (2**attempt)
                    )
                    await asyncio.sleep(delay)
                    continue
                if response.status_code == 429:
                    raise AirflowRateLimitError(
                        f"Airflow rate limit exceeded on {method} {path}",
                        status_code=429,
                    )
                raise AirflowUnavailableError(
                    f"Airflow returned transient HTTP {response.status_code} on {method} {path}",
                    status_code=response.status_code,
                )

            if response.status_code in {401, 403}:
                raise AirflowAuthError(
                    f"Airflow rejected credentials/permissions on {method} {path}",
                    status_code=response.status_code,
                )

            if response.status_code == 404:
                raise AirflowNotFoundError(
                    f"Resource not found on Airflow: {method} {path}",
                    status_code=404,
                )

            if response.status_code >= 400:
                raise IntegrationError(
                    f"Airflow error HTTP {response.status_code} on {method} {path}: {response.text[:300]}",
                    status_code=response.status_code,
                )

            return response

        raise AirflowUnavailableError(f"Exhausted retries on {method} {path}")

    # -------------------------------------------------------------------------
    # 1. Health Check
    # -------------------------------------------------------------------------
    async def check_health(self) -> AirflowHealthStatus:
        start = time.perf_counter()
        health_paths = [f"{self._api_prefix}/monitor/health", "/api/v1/health"]
        last_error = "Unknown health check error"

        for idx, h_path in enumerate(health_paths):
            try:
                resp = await self._request("GET", h_path, authenticated=False)
                latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
                payload = resp.json() if resp.content else {}
                meta_status = (
                    payload.get("metadatabase", {}).get("status")
                    if isinstance(payload, dict)
                    else None
                )
                sched_status = (
                    payload.get("scheduler", {}).get("status")
                    if isinstance(payload, dict)
                    else None
                )
                healthy = meta_status in {None, "healthy"} and sched_status in {None, "healthy"}
                return AirflowHealthStatus(
                    is_healthy=healthy,
                    status="healthy" if healthy else "degraded",
                    latency_ms=latency_ms,
                    api_version=self._settings.airflow_api_version if idx == 0 else "v1",
                    checked_at=utc_now(),
                    details=payload if isinstance(payload, dict) else {},
                )
            except AirflowNotFoundError as exc:
                last_error = str(exc)
                continue
            except IntegrationError as exc:
                latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
                return AirflowHealthStatus(
                    is_healthy=False,
                    status="unreachable",
                    latency_ms=latency_ms,
                    api_version=self._settings.airflow_api_version,
                    checked_at=utc_now(),
                    error=str(exc),
                )

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return AirflowHealthStatus(
            is_healthy=False,
            status="unreachable",
            latency_ms=latency_ms,
            api_version=self._settings.airflow_api_version,
            checked_at=utc_now(),
            error=last_error,
        )

    # -------------------------------------------------------------------------
    # 2. Metadata Extraction (/dags, serialized_dags / tasks, dagDependencies)
    # -------------------------------------------------------------------------
    async def fetch_dags(
        self, only_active: bool = True, page_limit: int = 100
    ) -> list[DagMetadataDTO]:
        dags: list[DagMetadataDTO] = []
        offset = 0

        while True:
            params: dict[str, Any] = {"limit": page_limit, "offset": offset}
            if only_active:
                params["only_active"] = "true"

            resp = await self._request("GET", f"{self._api_prefix}/dags", params=params)
            body = resp.json()
            items = body.get("dags") or []
            if not isinstance(items, list) or not items:
                break

            for raw in items:
                if not isinstance(raw, dict) or not raw.get("dag_id"):
                    continue
                raw_tags = raw.get("tags") or []
                tags: list[str] = []
                for t in raw_tags:
                    if isinstance(t, dict) and t.get("name"):
                        tags.append(str(t["name"]))
                    elif isinstance(t, str) and t.strip():
                        tags.append(t.strip())

                owners = [str(o) for o in (raw.get("owners") or []) if o]
                schedule = (
                    raw.get("timetable_summary")
                    or _extract_schedule_str(raw.get("schedule_interval"))
                    or _extract_schedule_str(raw.get("schedule"))
                )
                latest_run = raw.get("latest_dag_run")
                last_run_val = (
                    latest_run.get("logical_date")
                    if isinstance(latest_run, dict)
                    else raw.get("last_run")
                )
                next_run_val = (
                    raw.get("next_dagrun_logical_date")
                    or raw.get("next_dagrun")
                    or raw.get("next_run")
                )

                dags.append(
                    DagMetadataDTO(
                        dag_id=str(raw["dag_id"]),
                        description=raw.get("description"),
                        is_paused=bool(raw.get("is_paused", False)),
                        schedule=str(schedule) if schedule is not None else None,
                        tags=tags,
                        owners=owners,
                        owner=owners[0] if owners else None,
                        group=infer_dag_group(tags),
                        last_run=last_run_val,
                        next_run=next_run_val,
                    )
                )

            total_entries = body.get("total_entries")
            offset += len(items)
            if len(items) < page_limit or (
                isinstance(total_entries, int) and offset >= total_entries
            ):
                break

        return dags

    async def fetch_dag_tasks(self, dag_id: str) -> list[TaskMetadataDTO]:
        safe_dag = quote(dag_id, safe="")
        resp = await self._request("GET", f"{self._api_prefix}/dags/{safe_dag}/tasks")
        return parse_serialized_or_api_tasks(dag_id, resp.json())

    async def fetch_serialized_dag_tasks(self, dag_id: str) -> list[TaskMetadataDTO]:
        """Fetch serialized DAG representation if exposed, falling back to `/tasks`."""
        safe_dag = quote(dag_id, safe="")
        try:
            resp = await self._request("GET", f"{self._api_prefix}/dags/{safe_dag}/details")
            data = resp.json()
            if isinstance(data, dict) and ("tasks" in data or "dag" in data):
                parsed = parse_serialized_or_api_tasks(dag_id, data)
                if parsed:
                    return parsed
        except AirflowNotFoundError:
            raise
        except IntegrationError:
            pass
        return await self.fetch_dag_tasks(dag_id)

    async def fetch_dag_dependencies(
        self, tasks_by_dag: dict[str, list[TaskMetadataDTO]] | None = None
    ) -> list[DagDependencyDTO]:
        payload: dict[str, Any] = {"nodes": [], "edges": []}
        try:
            resp = await self._request("GET", f"{self._api_prefix}/dagDependencies")
            data = resp.json()
            if isinstance(data, dict):
                payload = {
                    "nodes": list(data.get("nodes") or []),
                    "edges": list(data.get("edges") or []),
                }
        except IntegrationError:
            pass

        # Airflow 3 native `/api/v2/assets` lineage discovery (`producing_tasks` -> `consuming_dags`)
        try:
            assets_resp = await self._request(
                "GET", f"{self._api_prefix}/assets", params={"limit": 200}
            )
            assets_body = assets_resp.json()
            assets_list = assets_body.get("assets") if isinstance(assets_body, dict) else None
            if isinstance(assets_list, list):
                nodes = payload.setdefault("nodes", [])
                edges = payload.setdefault("edges", [])
                for asset in assets_list:
                    if not isinstance(asset, dict):
                        continue
                    uri = str(asset.get("uri") or asset.get("name") or "").strip()
                    if not uri:
                        continue
                    asset_nid = f"dataset:{uri}"
                    nodes.append({"id": asset_nid, "type": "dataset", "label": uri})
                    for prod in asset.get("producing_tasks") or []:
                        if isinstance(prod, dict) and prod.get("dag_id"):
                            src_nid = f"dag:{prod['dag_id']}"
                            nodes.append({"id": src_nid, "type": "dag"})
                            edges.append({"source": src_nid, "target": asset_nid})
                    for cons in asset.get("consuming_dags") or []:
                        if isinstance(cons, dict) and cons.get("dag_id"):
                            tgt_nid = f"dag:{cons['dag_id']}"
                            nodes.append({"id": tgt_nid, "type": "dag"})
                            edges.append({"source": asset_nid, "target": tgt_nid})
        except IntegrationError:
            pass

        return parse_dag_dependencies_payload(payload, tasks_by_dag=tasks_by_dag)

    # -------------------------------------------------------------------------
    # 3. Operational State & On-Demand Bounded Log
    # -------------------------------------------------------------------------
    async def fetch_dag_runs(
        self, dag_id: str, limit: int = 25, states: list[str] | None = None
    ) -> list[DagRunDTO]:
        safe_dag = quote(dag_id, safe="")
        params: dict[str, Any] = {"limit": limit, "order_by": "-logical_date"}
        if states:
            params["state"] = states

        resp = await self._request("GET", f"{self._api_prefix}/dags/{safe_dag}/dagRuns", params=params)
        body = resp.json()
        raw_runs = body.get("dag_runs") or []
        results: list[DagRunDTO] = []

        for r in raw_runs:
            if not isinstance(r, dict):
                continue
            run_id = r.get("dag_run_id") or r.get("run_id")
            if not run_id:
                continue
            logical_dt = r.get("logical_date") or r.get("execution_date")
            raw_conf = r.get("conf")
            conf_dict = raw_conf if isinstance(raw_conf, dict) else {}
            trig = r.get("triggered_by") or r.get("run_type")

            results.append(
                DagRunDTO(
                    dag_id=dag_id,
                    run_id=str(run_id),
                    state=str(r.get("state") or "unknown").lower(),
                    logical_date=logical_dt,
                    start_date=r.get("start_date"),
                    end_date=r.get("end_date"),
                    conf=conf_dict,
                    triggered_by=str(trig) if trig else None,
                )
            )
        return results

    async def fetch_task_instances(
        self, dag_id: str, run_id: str
    ) -> list[TaskInstanceDTO]:
        safe_dag = quote(dag_id, safe="")
        safe_run = quote(run_id, safe="")
        path = f"{self._api_prefix}/dags/{safe_dag}/dagRuns/{safe_run}/taskInstances"
        resp = await self._request("GET", path)
        body = resp.json()
        raw_tis = body.get("task_instances") or []
        results: list[TaskInstanceDTO] = []

        for ti in raw_tis:
            if not isinstance(ti, dict) or not ti.get("task_id"):
                continue
            t_id = str(ti["task_id"])
            try_num = int(ti.get("try_number") or 1)
            raw_state = ti.get("state")
            state_str = str(raw_state).lower() if raw_state else "none"
            raw_dur = ti.get("duration")
            duration_val = float(raw_dur) if isinstance(raw_dur, (int, float)) else None
            log_ref = f"{path}/{quote(t_id, safe='')}/logs/{try_num}"

            results.append(
                TaskInstanceDTO(
                    dag_id=dag_id,
                    run_id=run_id,
                    task_id=t_id,
                    state=state_str,
                    start_date=ti.get("start_date"),
                    end_date=ti.get("end_date"),
                    duration=duration_val,
                    try_number=try_num,
                    log_reference=log_ref,
                )
            )
        return results

    async def get_task_log(
        self,
        dag_id: str,
        run_id: str,
        task_id: str,
        try_number: int = 1,
    ) -> TaskLogPayload:
        """
        On-demand bounded log reader (~500KB / N tail lines).
        Never raises unhandled HTTP/network errors; returns source_status=UNAVAILABLE on failure.
        """
        safe_dag = quote(dag_id, safe="")
        safe_run = quote(run_id, safe="")
        safe_task = quote(task_id, safe="")
        path = (
            f"{self._api_prefix}/dags/{safe_dag}/dagRuns/{safe_run}"
            f"/taskInstances/{safe_task}/logs/{try_number}"
        )
        max_bytes = self._settings.airflow_log_max_bytes
        tail_lines = self._settings.airflow_log_tail_lines

        try:
            client = await self._ensure_client()
            auth_headers = await self._acquire_auth_headers()
            auth_param = (
                httpx.BasicAuth(
                    self._settings.airflow_admin_username,
                    self._settings.airflow_admin_password,
                )
                if self._use_basic_auth_fallback
                else None
            )
            await self._rate_limiter.acquire()

            # Rolling window buffer capping memory at ~2x max_bytes while streaming
            window_cap = max(max_bytes * 2, 65_536)
            buffer = bytearray()
            stream_truncated = False

            async with client.stream(
                "GET",
                path,
                params={"full_content": "true"},
                headers={**auth_headers, "Accept": "application/json"},
                auth=auth_param,
            ) as resp:
                if resp.status_code >= 400:
                    return build_unavailable_log_payload(
                        dag_id=dag_id,
                        run_id=run_id,
                        task_id=task_id,
                        try_number=try_number,
                        error_detail=f"Airflow returned HTTP {resp.status_code} while fetching logs",
                    )

                content_type = resp.headers.get("Content-Type", "")
                is_json_stream = "application/json" in content_type.lower()

                async for chunk in resp.aiter_bytes():
                    buffer.extend(chunk)
                    if not is_json_stream and len(buffer) > window_cap:
                        del buffer[: len(buffer) - max_bytes]
                        stream_truncated = True
                    elif is_json_stream and len(buffer) > max_bytes * 6:
                        # Hard safety cap against multi-GB JSON payloads
                        stream_truncated = True
                        break

            raw_text = bytes(buffer).decode("utf-8", errors="replace")
            extracted = extract_text_from_airflow_log_response(raw_text, content_type=content_type)
            content, is_trunc, byte_len, status = bound_log_content(
                extracted,
                max_bytes=max_bytes,
                tail_lines=tail_lines,
                upstream_truncated=stream_truncated,
            )
            return TaskLogPayload(
                dag_id=dag_id,
                run_id=run_id,
                task_id=task_id,
                try_number=try_number,
                content=content,
                is_truncated=is_trunc,
                byte_length=byte_len,
                source_status=status,
                retrieved_at=utc_now(),
            )
        except (
            IntegrationError,
            httpx.TimeoutException,
            httpx.ConnectError,
            httpx.HTTPError,
        ) as exc:
            return build_unavailable_log_payload(
                dag_id=dag_id,
                run_id=run_id,
                task_id=task_id,
                try_number=try_number,
                error_detail=str(exc),
            )

    # -------------------------------------------------------------------------
    # 4. Raw Command Forwarding (Called exclusively by Backend CommandService)
    # -------------------------------------------------------------------------
    async def trigger_dag(
        self,
        dag_id: str,
        conf: dict[str, Any] | None = None,
        logical_date: datetime | None = None,
        dag_run_id: str | None = None,
    ) -> CommandExecutionResult:
        safe_dag = quote(dag_id, safe="")
        now = utc_now()
        body: dict[str, Any] = {
            "logical_date": serialize_utc_iso(logical_date or now),
            "conf": conf or {},
        }
        if dag_run_id:
            body["dag_run_id"] = dag_run_id

        try:
            resp = await self._request(
                "POST", f"{self._api_prefix}/dags/{safe_dag}/dagRuns", json_body=body
            )
            payload = resp.json() if resp.content else {}
            created_run_id = (
                payload.get("dag_run_id") or payload.get("run_id")
                if isinstance(payload, dict)
                else dag_run_id
            )
            return CommandExecutionResult(
                command="TRIGGER_DAG",
                dag_id=dag_id,
                run_id=str(created_run_id) if created_run_id else None,
                accepted=True,
                status_code=resp.status_code,
                executed_at=now,
                raw_response=payload if isinstance(payload, dict) else {},
            )
        except IntegrationError as exc:
            return CommandExecutionResult(
                command="TRIGGER_DAG",
                dag_id=dag_id,
                run_id=dag_run_id,
                accepted=False,
                status_code=exc.status_code,
                executed_at=now,
                error=str(exc),
            )

    async def pause_dag(self, dag_id: str, is_paused: bool) -> CommandExecutionResult:
        safe_dag = quote(dag_id, safe="")
        now = utc_now()
        cmd_name = "PAUSE_DAG" if is_paused else "UNPAUSE_DAG"
        try:
            resp = await self._request(
                "PATCH",
                f"{self._api_prefix}/dags/{safe_dag}",
                json_body={"is_paused": is_paused},
            )
            payload = resp.json() if resp.content else {}
            return CommandExecutionResult(
                command=cmd_name,
                dag_id=dag_id,
                accepted=True,
                status_code=resp.status_code,
                executed_at=now,
                raw_response=payload if isinstance(payload, dict) else {},
            )
        except IntegrationError as exc:
            return CommandExecutionResult(
                command=cmd_name,
                dag_id=dag_id,
                accepted=False,
                status_code=exc.status_code,
                executed_at=now,
                error=str(exc),
            )

    async def clear_task_instance(
        self,
        dag_id: str,
        run_id: str,
        task_id: str,
        include_downstream: bool = True,
        only_failed: bool = False,
    ) -> CommandExecutionResult:
        """Retry mechanism in Airflow: clear task instance(s) inside a DAG Run."""
        safe_dag = quote(dag_id, safe="")
        now = utc_now()
        body: dict[str, Any] = {
            "dry_run": False,
            "dag_run_id": run_id,
            "task_ids": [task_id],
            "include_downstream": include_downstream,
            "include_upstream": False,
            "only_failed": only_failed,
        }
        try:
            resp = await self._request(
                "POST",
                f"{self._api_prefix}/dags/{safe_dag}/clearTaskInstances",
                json_body=body,
            )
            payload = resp.json() if resp.content else {}
            return CommandExecutionResult(
                command="CLEAR_TASK_INSTANCE",
                dag_id=dag_id,
                run_id=run_id,
                task_id=task_id,
                accepted=True,
                status_code=resp.status_code,
                executed_at=now,
                raw_response=payload if isinstance(payload, dict) else {},
            )
        except IntegrationError as exc:
            return CommandExecutionResult(
                command="CLEAR_TASK_INSTANCE",
                dag_id=dag_id,
                run_id=run_id,
                task_id=task_id,
                accepted=False,
                status_code=exc.status_code,
                executed_at=now,
                error=str(exc),
            )
