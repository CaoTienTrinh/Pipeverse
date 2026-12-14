"""Fixed read-only projections for the local VASHA workspace."""
import json
import os
from threading import Lock
from datetime import date
from urllib.request import Request, urlopen

# WGS84 [longitude, latitude]. Static geographic reference independent of Silver.
# Centers follow the original map. Validation envelopes follow DE silver_logistics.
GEOGRAPHY = {
    "Jilin": ([126.555, 43.87], [[125.5, 42.0], [131.3, 45.0]]),
    "Chongqing": ([106.55, 29.56], [[105.2, 28.1], [110.3, 32.3]]),
    "Hangzhou": ([120.16, 30.27], [[118.3, 29.1], [121.0, 30.7]]),
    "Shanghai": ([121.47, 31.23], [[120.8, 30.6], [122.2, 31.9]]),
    "Yantai": ([121.45, 37.46], [[119.5, 36.2], [122.0, 38.5]]),
}
# One scope for the local demo. Never accept a scope or role from the browser.
CITIES = frozenset(GEOGRAPHY).intersection(
    os.environ.get("VASHA_MAP_CITIES", ",".join(GEOGRAPHY)).split(","))


def geography():
    return [{"city": name, "center": GEOGRAPHY[name][0], "bounds": GEOGRAPHY[name][1]}
            for name in sorted(CITIES)]


def window(params):
    start = date.fromisoformat(params["day"])
    end = date.fromisoformat(params.get("end", params["day"]))
    hour = int(params.get("hour", "24"))
    mode = params.get("task_type", "all")
    if start > end or not 1 <= hour <= 24 or mode not in {"all", "pickup", "delivery"}:
        raise ValueError("filter")
    predicate = f"event_date BETWEEN DATE '{start}' AND DATE '{end}' AND hour_of_day < {hour}"
    if mode != "all":
        predicate += f" AND task_type='{mode}'"
    return predicate


def overview(params):
    if not CITIES:
        return {"cities": []}
    names = ", ".join(f"'{city}'" for city in sorted(CITIES))
    source = f"""FROM silver.unified_tasks WHERE city IN ({names})
        AND is_valid_coord AND event_date IS NOT NULL"""
    if not params.get("day"):
        days = warehouse(f"""SELECT event_date AS day {source} GROUP BY event_date
            ORDER BY count(DISTINCT city) DESC, count(*) DESC, event_date DESC LIMIT 1""")
        if not days:
            return {"cities": []}
        params = {**params, "day": days[0]["day"]}
    cities = warehouse(f"""
        WITH catalog AS (SELECT DISTINCT city {source}),
        stats AS (SELECT city, count(*) AS tasks, count(DISTINCT courier_key) AS groups_count,
            count(*) FILTER (WHERE task_type='pickup') AS pickup,
            count(*) FILTER (WHERE task_type='delivery') AS delivery,
            count(DISTINCT event_date) AS days,
            min(lng) AS west, min(lat) AS south, max(lng) AS east, max(lat) AS north
            {source} AND {window(params)} GROUP BY city)
        SELECT * FROM catalog LEFT JOIN stats USING (city) ORDER BY city""")
    return {"cities": cities, "day": params["day"], "end": params.get("end", params["day"])}


def fetch(url, payload=None):
    request = Request(url, json.dumps(payload).encode() if payload is not None else None,
                      {"Content-Type": "application/json"})
    with urlopen(request, timeout=12) as response:
        return json.load(response)


# DE initializes the warehouse in read/write mode before opening a read-only
# connection. Overlapping requests to that endpoint can conflict in DuckDB.
_warehouse_lock = Lock()


def warehouse(query):
    with _warehouse_lock:
        return fetch("http://127.0.0.1:8080/warehouse/sql", {"sql": query, "max_rows": 5000})["rows"]


def tasks(params):
    city = params.get("city", "")
    if city not in CITIES:
        raise ValueError("city")
    source = f"FROM silver.unified_tasks WHERE city='{city}' AND is_valid_coord AND event_date IS NOT NULL"
    if not params.get("day"):
        return warehouse(f"SELECT event_date AS day, count(*) AS n {source} GROUP BY event_date ORDER BY day")
    return warehouse(f"""SELECT order_id, courier_key, region_id, task_type, lat, lng,
        accept_dt, finish_dt, is_valid_duration, count(*) OVER () AS total
        {source} AND {window(params)} ORDER BY accept_dt, task_type, order_id LIMIT 5000""")


def pipeline():
    api = "http://127.0.0.1:4200/api/"
    runs = fetch(api + "flow_runs/filter", {
        "flows": {"name": {"any_": ["build-logistics-medallion"]}},
        "sort": "START_TIME_DESC", "limit": 5})
    def summary(row):
        return {k: row.get(k) for k in ("name", "state_type", "start_time", "total_run_time")}
    result = []
    for run in runs:
        stages = fetch(api + "task_runs/filter", {"flow_runs": {"id": {"any_": [run["id"]]}}, "limit": 100})
        result.append({**summary(run), "tasks": [summary(stage) for stage in stages]})
    return result
