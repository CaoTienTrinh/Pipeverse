from __future__ import annotations

import csv
import json
import logging
import os
from pathlib import Path
import time
from typing import Any

logger = logging.getLogger("pipeverse.demo.scenarios")

SAMPLE_DATA_DIR = Path(__file__).resolve().parent / "sample_data"
DEFAULT_SALES_CSV = SAMPLE_DATA_DIR / "sales_orders.csv"
DEFAULT_FLAGS_JSON = SAMPLE_DATA_DIR / "demo_flags.json"

CLEAN_SALES_ROWS: list[dict[str, str]] = [
    {
        "order_id": "ORD-2026-0039",
        "customer_id": "CUST-101",
        "product_sku": "SKU-PIPE-01",
        "quantity": "2",
        "amount": "450.00",
        "currency": "USD",
        "order_ts": "2026-11-25T08:15:00Z",
    },
    {
        "order_id": "ORD-2026-0040",
        "customer_id": "CUST-104",
        "product_sku": "SKU-PIPE-02",
        "quantity": "1",
        "amount": "1299.50",
        "currency": "USD",
        "order_ts": "2026-11-25T08:20:10Z",
    },
    {
        "order_id": "ORD-2026-0041",
        "customer_id": "CUST-107",
        "product_sku": "SKU-PIPE-03",
        "quantity": "5",
        "amount": "875.25",
        "currency": "USD",
        "order_ts": "2026-11-25T08:31:45Z",
    },
    {
        "order_id": "ORD-2026-0042",
        "customer_id": "CUST-109",
        "product_sku": "SKU-PIPE-01",
        "quantity": "3",
        "amount": "1200.00",
        "currency": "USD",
        "order_ts": "2026-11-25T08:42:00Z",
    },
    {
        "order_id": "ORD-2026-0043",
        "customer_id": "CUST-112",
        "product_sku": "SKU-PIPE-04",
        "quantity": "1",
        "amount": "320.00",
        "currency": "USD",
        "order_ts": "2026-11-25T08:55:12Z",
    },
]

ENV_FLAG_MAP: dict[str, str] = {
    "E-01": "DEMO_FAIL_E01_INVALID_SCHEMA",
    "E-02": "DEMO_FAIL_E02_DB_SECRET_LEAK",
    "E-03": "DEMO_FAIL_E03_TASK_TIMEOUT",
    "E-04": "DEMO_FAIL_E04_UPSTREAM_FAILURE",
}


def load_runtime_flags(flags_path: Path | None = None) -> set[str]:
    """Read active failure codes from JSON toggle file and environment variables."""
    active: set[str] = set()
    target_path = flags_path or DEFAULT_FLAGS_JSON

    if target_path.exists():
        try:
            raw = json.loads(target_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for code, enabled in raw.items():
                    if enabled:
                        active.add(str(code).upper())
        except (OSError, json.JSONDecodeError):
            pass

    for code, env_name in ENV_FLAG_MAP.items():
        if os.getenv(env_name, "false").strip().lower() in {"1", "true", "yes", "on"}:
            active.add(code)

    return active


def resolve_active_failures(
    context: dict[str, Any] | None = None,
    *,
    flags_path: Path | None = None,
) -> set[str]:
    """
    Determine active failure scenarios from:
      1. `dag_run.conf` (`{"inject_error": "E-01"}` or `{"inject_errors": ["E-01", "E-02"]}`)
      2. Runtime JSON toggle file (`demo_flags.json`)
      3. Container environment variables (`DEMO_FAIL_E01_...`)
    """
    active = load_runtime_flags(flags_path=flags_path)
    if not context:
        return active

    conf: dict[str, Any] = {}
    dag_run = context.get("dag_run")
    if dag_run is not None and hasattr(dag_run, "conf") and isinstance(dag_run.conf, dict):
        conf = dag_run.conf
    elif isinstance(context.get("params"), dict):
        conf = context["params"]
    elif isinstance(context.get("conf"), dict):
        conf = context["conf"]

    single = conf.get("inject_error")
    if isinstance(single, str) and single.strip():
        active.add(single.strip().upper())

    multi = conf.get("inject_errors")
    if isinstance(multi, list):
        for item in multi:
            if item:
                active.add(str(item).strip().upper())

    # Allow explicit override to skip errors on retry if requested via conf
    disabled = conf.get("disable_errors")
    if isinstance(disabled, list):
        for item in disabled:
            active.discard(str(item).strip().upper())

    return active


def write_sales_csv(corrupt_e01: bool = False, csv_path: Path | None = None) -> Path:
    """Write either clean or E-01-corrupted `sales_orders.csv` for live retry demos."""
    target = csv_path or DEFAULT_SALES_CSV
    target.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "order_id",
        "customer_id",
        "product_sku",
        "quantity",
        "amount",
        "currency",
        "order_ts",
    ]
    rows = [dict(r) for r in CLEAN_SALES_ROWS]
    if corrupt_e01:
        rows[3]["amount"] = "twelve_hundred_usd"

    with target.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return target


# ==============================================================================
# Core Demo Task Callables (`sales_etl`)
# ==============================================================================
def run_extract_sales(
    *,
    csv_path: Path | None = None,
    flags_path: Path | None = None,
    **context: Any,
) -> dict[str, Any]:
    """
    Step 1 of `sales_etl`.
    Hooks E-04 (Upstream Failure -> triggers cascading `upstream_failed` downstream).
    """
    active = resolve_active_failures(context, flags_path=flags_path)
    if "E-04" in active:
        msg = (
            "[E-04] UpstreamSourceUnavailableError: Partner Order Ingestion API "
            "(https://partner-feed.internal/v2/orders) returned HTTP 503 Service Unavailable. "
            "Downstream tasks (validate_sales, transform_sales, load_sales) cannot proceed; "
            "fix upstream feed before retrying."
        )
        logger.error(msg)
        raise RuntimeError(msg)

    target_csv = csv_path or DEFAULT_SALES_CSV
    if not target_csv.exists():
        write_sales_csv(corrupt_e01=False, csv_path=target_csv)

    with target_csv.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    logger.info("Extracted %d raw sales records from %s", len(rows), target_csv.name)
    return {"record_count": len(rows), "source_file": str(target_csv)}


def run_validate_sales(
    *,
    csv_path: Path | None = None,
    flags_path: Path | None = None,
    **context: Any,
) -> dict[str, Any]:
    """
    Step 2 of `sales_etl`.
    Hooks E-01 (Main Demo Failure: string literal in numeric `amount` column).
    Fixing `sales_orders.csv` (or clearing E-01 flag) allows Retry to succeed immediately!
    """
    active = resolve_active_failures(context, flags_path=flags_path)
    target_csv = csv_path or DEFAULT_SALES_CSV
    if not target_csv.exists():
        write_sales_csv(corrupt_e01=("E-01" in active), csv_path=target_csv)

    with target_csv.open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    # If E-01 was triggered dynamically via dag_run.conf without pre-editing the file,
    # mirror the exact row-5 schema violation in memory for consistent evidence logging.
    if "E-01" in active and rows:
        idx = min(3, len(rows) - 1)
        rows[idx] = dict(rows[idx])
        rows[idx]["amount"] = "twelve_hundred_usd"

    total_amount = 0.0
    for line_no, row in enumerate(rows, start=2):
        raw_amount = str(row.get("amount", "")).strip()
        order_id = row.get("order_id", "UNKNOWN")
        try:
            val = float(raw_amount)
            if val < 0:
                raise ValueError("Negative amount not allowed")
            total_amount += val
        except ValueError as exc:
            err_msg = (
                f"[E-01] SchemaValidationError in {target_csv.name} at line {line_no} "
                f"(order_id={order_id}): Column 'amount' expected numeric float64, "
                f"got invalid string value '{raw_amount}'. "
                f"Action: Fix '{raw_amount}' in {target_csv.name} and Retry task 'validate_sales'."
            )
            logger.error(err_msg)
            raise ValueError(err_msg) from exc

    logger.info(
        "Validated %d sales rows successfully (total_amount=%.2f USD).",
        len(rows),
        total_amount,
    )
    return {"validated_rows": len(rows), "total_amount": round(total_amount, 2)}


def run_transform_sales(
    *,
    flags_path: Path | None = None,
    max_sla_seconds: float = 15.0,
    **context: Any,
) -> dict[str, Any]:
    """
    Step 3 of `sales_etl`.
    Hooks E-03 (Slow / Execution Timeout exceedance).
    """
    active = resolve_active_failures(context, flags_path=flags_path)
    if "E-03" in active:
        conf = (
            context.get("conf")
            if isinstance(context.get("conf"), dict)
            else (
                context["dag_run"].conf
                if context.get("dag_run") is not None
                and isinstance(getattr(context["dag_run"], "conf", None), dict)
                else {}
            )
        )
        sleep_sec = float(
            conf.get("e03_sleep_sec", os.getenv("DEMO_E03_SLEEP_SECONDS", "0.05"))
        )
        logger.warning(
            "[E-03] PerformanceWarning: Shuffle partition skew detected in transform_sales "
            "(estimated duration %.1fs > SLA %.1fs)...",
            max(sleep_sec, max_sla_seconds + 5.0),
            max_sla_seconds,
        )
        # Cap local blocking sleep when tiny test override is passed, else sleep configured time
        time.sleep(min(sleep_sec, 60.0))
        timeout_msg = (
            f"[E-03] AirflowTaskTimeout: Task 'transform_sales' exceeded execution SLA "
            f"threshold of {max_sla_seconds:.1f}s while aggregating currency exchange rates."
        )
        logger.error(timeout_msg)
        raise TimeoutError(timeout_msg)

    logger.info("Transformed clean sales dataset and enriched FX rates.")
    return {"status": "transformed", "curated_asset": "pipeverse://warehouse/clean_sales"}


def run_load_sales(
    *,
    flags_path: Path | None = None,
    **context: Any,
) -> dict[str, Any]:
    """
    Step 4 of `sales_etl`.
    Hooks E-02 (Sensitive DSN & Bearer Token leak in error log to test AI Redactor/Masker).
    """
    active = resolve_active_failures(context, flags_path=flags_path)
    if "E-02" in active:
        # Deliberately emits sensitive connection URI & token for AI Layer C4 Masker verification
        leaked_dsn = (
            "postgres://pipeverse_etl:SuperSecretProdPass2026!@warehouse-pg.internal:5432/pipeverse_dw"
        )
        leaked_token = "Bearer sk-live-pipeverse-998877665544332211"
        err_msg = (
            f"[E-02] OperationalError: FATAL password authentication failed when connecting to "
            f"warehouse URI {leaked_dsn} with upstream sync header Authorization={leaked_token}"
        )
        logger.error(err_msg)
        raise ConnectionError(err_msg)

    logger.info("Published curated sales dataset to pipeverse://warehouse/clean_sales.")
    return {"published_asset": "pipeverse://warehouse/clean_sales"}
