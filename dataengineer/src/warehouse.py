from __future__ import annotations

import json
import os
import re
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

from src.storage import MinioStorageClient

_SAFE_IDENT = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
_FORBIDDEN_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|COPY|ATTACH|DETACH|EXPORT|IMPORT|PRAGMA)\b",
    re.IGNORECASE,
)


def _validate_ident(name: str, label: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", name.strip().lower())
    if not cleaned or not _SAFE_IDENT.match(cleaned):
        raise ValueError(f"Invalid SQL identifier for {label}: {name!r}")
    return cleaned


class DuckDBWarehouse:
    """Persistent DuckDB analytical warehouse with Medallion schemas (bronze/silver/gold/meta)."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path).resolve()
        self._path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def db_path(self) -> Path:
        return self._path

    def init_warehouse(self) -> dict[str, Any]:
        con = duckdb.connect(str(self._path))
        try:
            for schema in ("bronze", "silver", "gold", "meta", "quarantine"):
                con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS meta.ingestion_runs (
                    run_id VARCHAR PRIMARY KEY,
                    source_file VARCHAR NOT NULL,
                    target_layer VARCHAR NOT NULL,
                    table_name VARCHAR NOT NULL,
                    minio_object_key VARCHAR,
                    row_count BIGINT NOT NULL,
                    col_count INTEGER NOT NULL,
                    ingested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS meta.schema_registry (
                    schema_id VARCHAR PRIMARY KEY,
                    dataset_group VARCHAR NOT NULL,
                    table_name VARCHAR NOT NULL,
                    canonical_file_type VARCHAR NOT NULL,
                    compression VARCHAR NOT NULL,
                    minio_parquet_key VARCHAR NOT NULL,
                    minio_schema_key VARCHAR NOT NULL,
                    row_count BIGINT NOT NULL,
                    col_count INTEGER NOT NULL,
                    schema_json VARCHAR NOT NULL,
                    extracted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS meta.quality_runs (
                    run_id VARCHAR PRIMARY KEY,
                    table_name VARCHAR NOT NULL,
                    schema_name VARCHAR NOT NULL,
                    contract_name VARCHAR NOT NULL,
                    status VARCHAR NOT NULL,
                    total_rows BIGINT NOT NULL,
                    passed_rules INTEGER NOT NULL,
                    failed_rules INTEGER NOT NULL,
                    quarantined_rows BIGINT NOT NULL,
                    report_json VARCHAR NOT NULL,
                    checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS meta.schema_drift_events (
                    drift_id VARCHAR PRIMARY KEY,
                    table_name VARCHAR NOT NULL,
                    previous_schema_id VARCHAR,
                    current_schema_id VARCHAR,
                    has_drift BOOLEAN NOT NULL,
                    has_breaking_drift BOOLEAN NOT NULL,
                    summary VARCHAR NOT NULL,
                    changes_json VARCHAR NOT NULL,
                    detected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        finally:
            con.close()
        return {
            "db_path": str(self._path),
            "schemas": ["bronze", "silver", "gold", "meta", "quarantine"],
            "initialized": True,
        }

    def load_parquet(
        self,
        *,
        parquet_path: str | Path,
        layer: str,
        table_name: str,
        source_file: str,
        minio_object_key: str | None = None,
    ) -> dict[str, Any]:
        self.init_warehouse()
        safe_layer = _validate_ident(layer, "layer")
        safe_table = _validate_ident(table_name, "table_name")
        fqn = f"{safe_layer}.{safe_table}"

        con = duckdb.connect(str(self._path))
        try:
            con.execute(f"CREATE SCHEMA IF NOT EXISTS {safe_layer}")
            con.execute(
                f"CREATE OR REPLACE TABLE {fqn} AS SELECT * FROM read_parquet(?)",
                [str(parquet_path)],
            )
            row_count = int(con.execute(f"SELECT COUNT(*) FROM {fqn}").fetchone()[0])
            col_count = int(
                con.execute(
                    """
                    SELECT COUNT(*) FROM information_schema.columns
                    WHERE table_schema = ? AND table_name = ?
                    """,
                    [safe_layer, safe_table],
                ).fetchone()[0]
            )
            run_id = uuid.uuid4().hex[:12]
            con.execute(
                """
                INSERT INTO meta.ingestion_runs
                    (run_id, source_file, target_layer, table_name, minio_object_key, row_count, col_count)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    run_id,
                    source_file,
                    safe_layer,
                    safe_table,
                    minio_object_key,
                    row_count,
                    col_count,
                ],
            )
        finally:
            con.close()

        return {
            "run_id": run_id,
            "db_path": str(self._path),
            "table": fqn,
            "row_count": row_count,
            "col_count": col_count,
        }

    def upsert_parquet(
        self,
        *,
        parquet_path: str | Path,
        layer: str,
        table_name: str,
        key_columns: list[str],
        source_file: str,
        minio_object_key: str | None = None,
    ) -> dict[str, Any]:
        """
        Idempotent transactional UPSERT from Parquet into DuckDB using business key columns.
        Re-loading overlapping batches replaces matching keys instead of duplicating rows (AC-14).
        """
        if not key_columns:
            raise ValueError("key_columns must be non-empty for upsert_parquet")

        self.init_warehouse()
        safe_layer = _validate_ident(layer, "layer")
        safe_table = _validate_ident(table_name, "table_name")
        safe_keys = [_validate_ident(k, "key_column") for k in key_columns]
        fqn = f"{safe_layer}.{safe_table}"

        partition_expr = ", ".join(safe_keys)
        join_cond = " AND ".join(f"{fqn}.{k} IS NOT DISTINCT FROM _stg_upsert.{k}" for k in safe_keys)

        con = duckdb.connect(str(self._path))
        try:
            con.execute(f"CREATE SCHEMA IF NOT EXISTS {safe_layer}")
            con.execute("BEGIN TRANSACTION")
            con.execute(
                f"""
                CREATE OR REPLACE TEMP TABLE _stg_upsert AS
                SELECT *
                FROM read_parquet(?)
                QUALIFY ROW_NUMBER() OVER (PARTITION BY {partition_expr}) = 1
                """,
                [str(parquet_path)],
            )
            incoming_rows = int(con.execute("SELECT COUNT(*) FROM _stg_upsert").fetchone()[0])

            exists = (
                con.execute(
                    """
                    SELECT COUNT(*) FROM information_schema.tables
                    WHERE table_schema = ? AND table_name = ?
                    """,
                    [safe_layer, safe_table],
                ).fetchone()[0]
                > 0
            )

            if not exists:
                con.execute(f"CREATE TABLE {fqn} AS SELECT * FROM _stg_upsert")
            elif incoming_rows > 0:
                con.execute(f"DELETE FROM {fqn} USING _stg_upsert WHERE {join_cond}")
                con.execute(f"INSERT INTO {fqn} SELECT * FROM _stg_upsert")

            row_count = int(con.execute(f"SELECT COUNT(*) FROM {fqn}").fetchone()[0])
            col_count = int(
                con.execute(
                    """
                    SELECT COUNT(*) FROM information_schema.columns
                    WHERE table_schema = ? AND table_name = ?
                    """,
                    [safe_layer, safe_table],
                ).fetchone()[0]
            )
            run_id = uuid.uuid4().hex[:12]
            con.execute(
                """
                INSERT INTO meta.ingestion_runs
                    (run_id, source_file, target_layer, table_name, minio_object_key, row_count, col_count)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    run_id,
                    source_file,
                    safe_layer,
                    safe_table,
                    minio_object_key,
                    row_count,
                    col_count,
                ],
            )
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        finally:
            con.close()

        return {
            "run_id": run_id,
            "db_path": str(self._path),
            "table": fqn,
            "key_columns": safe_keys,
            "incoming_rows": incoming_rows,
            "row_count": row_count,
            "col_count": col_count,
        }

    def register_schema(
        self,
        *,
        dataset_group: str,
        table_name: str,
        canonical_file_type: str,
        compression: str,
        minio_parquet_key: str,
        minio_schema_key: str,
        row_count: int,
        col_count: int,
        schema_dict: dict[str, Any],
    ) -> dict[str, Any]:
        self.init_warehouse()
        safe_table = _validate_ident(table_name, "table_name")
        schema_id = uuid.uuid4().hex[:12]
        schema_json = json.dumps(schema_dict, ensure_ascii=False)

        con = duckdb.connect(str(self._path))
        try:
            con.execute(
                """
                INSERT INTO meta.schema_registry (
                    schema_id, dataset_group, table_name, canonical_file_type,
                    compression, minio_parquet_key, minio_schema_key,
                    row_count, col_count, schema_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    schema_id,
                    dataset_group,
                    safe_table,
                    canonical_file_type,
                    compression,
                    minio_parquet_key,
                    minio_schema_key,
                    row_count,
                    col_count,
                    schema_json,
                ],
            )
        finally:
            con.close()

        return {
            "schema_id": schema_id,
            "dataset_group": dataset_group,
            "table_name": safe_table,
            "canonical_file_type": canonical_file_type,
            "compression": compression,
        }

    def list_schemas(self, limit: int = 100) -> list[dict[str, Any]]:
        self.init_warehouse()
        con = duckdb.connect(str(self._path), read_only=True)
        try:
            rows = con.execute(
                """
                SELECT schema_id, dataset_group, table_name, canonical_file_type,
                       compression, minio_parquet_key, minio_schema_key,
                       row_count, col_count, extracted_at
                FROM meta.schema_registry
                ORDER BY extracted_at DESC
                LIMIT ?
                """,
                [limit],
            ).fetchall()
        finally:
            con.close()

        return [
            {
                "schema_id": r[0],
                "dataset_group": r[1],
                "table_name": r[2],
                "canonical_file_type": r[3],
                "compression": r[4],
                "minio_parquet_key": r[5],
                "minio_schema_key": r[6],
                "row_count": int(r[7]),
                "col_count": int(r[8]),
                "extracted_at": r[9].isoformat() if r[9] else None,
            }
            for r in rows
        ]

    def get_schema(self, table_name: str) -> dict[str, Any] | None:
        self.init_warehouse()
        safe_table = _validate_ident(table_name, "table_name")
        con = duckdb.connect(str(self._path), read_only=True)
        try:
            row = con.execute(
                """
                SELECT schema_id, dataset_group, table_name, canonical_file_type,
                       compression, minio_parquet_key, minio_schema_key,
                       row_count, col_count, schema_json, extracted_at
                FROM meta.schema_registry
                WHERE table_name = ?
                ORDER BY extracted_at DESC
                LIMIT 1
                """,
                [safe_table],
            ).fetchone()
        finally:
            con.close()

        if row is None:
            return None
        return {
            "schema_id": row[0],
            "dataset_group": row[1],
            "table_name": row[2],
            "canonical_file_type": row[3],
            "compression": row[4],
            "minio_parquet_key": row[5],
            "minio_schema_key": row[6],
            "row_count": int(row[7]),
            "col_count": int(row[8]),
            "schema": json.loads(row[9]),
            "extracted_at": row[10].isoformat() if row[10] else None,
        }

    def record_drift_event(self, drift_dict: dict[str, Any]) -> dict[str, Any]:
        self.init_warehouse()
        drift_id = uuid.uuid4().hex[:12]
        con = duckdb.connect(str(self._path))
        try:
            con.execute(
                """
                INSERT INTO meta.schema_drift_events (
                    drift_id, table_name, previous_schema_id, current_schema_id,
                    has_drift, has_breaking_drift, summary, changes_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    drift_id,
                    drift_dict["table_name"],
                    drift_dict.get("previous_schema_id"),
                    drift_dict.get("current_schema_id"),
                    bool(drift_dict.get("has_drift", False)),
                    bool(drift_dict.get("has_breaking_drift", False)),
                    str(drift_dict.get("summary", "")),
                    json.dumps(drift_dict.get("changes", []), ensure_ascii=False),
                ],
            )
        finally:
            con.close()
        return {"drift_id": drift_id, **drift_dict}

    def list_drift_events(
        self,
        *,
        table_name: str | None = None,
        breaking_only: bool = False,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        self.init_warehouse()
        clauses: list[str] = []
        params: list[Any] = []
        if table_name:
            clauses.append("table_name = ?")
            params.append(_validate_ident(table_name, "table_name"))
        if breaking_only:
            clauses.append("has_breaking_drift = TRUE")
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        con = duckdb.connect(str(self._path), read_only=True)
        try:
            rows = con.execute(
                f"""
                SELECT drift_id, table_name, previous_schema_id, current_schema_id,
                       has_drift, has_breaking_drift, summary, changes_json, detected_at
                FROM meta.schema_drift_events
                {where_sql}
                ORDER BY detected_at DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
        finally:
            con.close()

        return [
            {
                "drift_id": r[0],
                "table_name": r[1],
                "previous_schema_id": r[2],
                "current_schema_id": r[3],
                "has_drift": bool(r[4]),
                "has_breaking_drift": bool(r[5]),
                "summary": r[6],
                "changes": json.loads(r[7]),
                "detected_at": r[8].isoformat() if r[8] else None,
            }
            for r in rows
        ]

    def list_quality_runs(
        self,
        *,
        table_name: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        self.init_warehouse()
        clauses: list[str] = []
        params: list[Any] = []
        if table_name:
            clauses.append("table_name = ?")
            params.append(_validate_ident(table_name, "table_name"))
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        con = duckdb.connect(str(self._path), read_only=True)
        try:
            rows = con.execute(
                f"""
                SELECT run_id, table_name, schema_name, contract_name, status,
                       total_rows, passed_rules, failed_rules, quarantined_rows,
                       report_json, checked_at
                FROM meta.quality_runs
                {where_sql}
                ORDER BY checked_at DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
        finally:
            con.close()

        return [
            {
                "run_id": r[0],
                "table_name": r[1],
                "schema_name": r[2],
                "contract_name": r[3],
                "status": r[4],
                "total_rows": int(r[5]),
                "passed_rules": int(r[6]),
                "failed_rules": int(r[7]),
                "quarantined_rows": int(r[8]),
                "report": json.loads(r[9]),
                "checked_at": r[10].isoformat() if r[10] else None,
            }
            for r in rows
        ]

    def get_quarantine_rows(
        self,
        table_name: str,
        *,
        limit: int = 100,
    ) -> dict[str, Any]:
        self.init_warehouse()
        safe_table = _validate_ident(table_name, "table_name")
        con = duckdb.connect(str(self._path), read_only=True)
        try:
            exists = con.execute(
                """
                SELECT COUNT(*) FROM information_schema.tables
                WHERE table_schema = 'quarantine' AND table_name = ?
                """,
                [safe_table],
            ).fetchone()[0]
            if not exists:
                return {
                    "table_name": safe_table,
                    "quarantined_count": 0,
                    "rows": [],
                }
            total = int(
                con.execute(f"SELECT COUNT(*) FROM quarantine.{safe_table}").fetchone()[0]
            )
            cursor = con.execute(
                f"SELECT * FROM quarantine.{safe_table} LIMIT ?",
                [limit],
            )
            cols = [d[0] for d in cursor.description]
            raw_rows = cursor.fetchall()
        finally:
            con.close()

        rows = [
            {
                k: (v.isoformat() if hasattr(v, "isoformat") else v)
                for k, v in zip(cols, r, strict=True)
            }
            for r in raw_rows
        ]
        return {
            "table_name": safe_table,
            "quarantined_count": total,
            "returned_count": len(rows),
            "rows": rows,
        }

    def list_tables(self) -> list[dict[str, Any]]:
        self.init_warehouse()
        con = duckdb.connect(str(self._path), read_only=True)
        try:
            rows = con.execute(
                """
                SELECT table_schema, table_name
                FROM information_schema.tables
                WHERE table_schema IN ('bronze', 'silver', 'gold', 'meta')
                ORDER BY table_schema, table_name
                """
            ).fetchall()
            tables: list[dict[str, Any]] = []
            for schema_name, tbl_name in rows:
                cnt = int(
                    con.execute(f"SELECT COUNT(*) FROM {schema_name}.{tbl_name}").fetchone()[0]
                )
                tables.append(
                    {
                        "schema": schema_name,
                        "table": tbl_name,
                        "full_name": f"{schema_name}.{tbl_name}",
                        "row_count": cnt,
                    }
                )
            return tables
        finally:
            con.close()

    def query_sql(self, sql: str, max_rows: int = 200) -> dict[str, Any]:
        t0 = time.perf_counter()
        cleaned = sql.strip().rstrip(";")
        if not cleaned.lower().startswith(("select", "with")):
            raise ValueError("Only read-only SELECT / WITH queries are allowed")
        if _FORBIDDEN_SQL.search(cleaned):
            raise ValueError("Forbidden SQL keyword detected")

        self.init_warehouse()
        con = duckdb.connect(str(self._path), read_only=True)
        try:
            con.execute("SET enable_external_access = false")
            con.execute("SET memory_limit = '512MB'")
            con.execute("SET lock_configuration = true")
            cursor = con.execute(f"SELECT * FROM ({cleaned}) AS _q LIMIT {max_rows}")
            col_names = [desc[0] for desc in cursor.description]
            raw_rows = cursor.fetchall()
        finally:
            con.close()

        rows = [dict(zip(col_names, r, strict=True)) for r in raw_rows]
        return {
            "db_path": str(self._path),
            "columns": col_names,
            "row_count": len(rows),
            "rows": rows,
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
        }

    def checkpoint(self) -> None:
        """Flush WAL into the main .duckdb file before snapshotting/syncing."""
        self.init_warehouse()
        con = duckdb.connect(str(self._path))
        try:
            con.execute("CHECKPOINT")
        finally:
            con.close()

    def push_to_minio(
        self,
        storage: MinioStorageClient,
        *,
        object_key: str = "warehouse/warehouse.duckdb",
        keep_snapshot: bool = True,
    ) -> dict[str, Any]:
        """Safely CHECKPOINT and upload warehouse.duckdb to MinIO."""
        self.checkpoint()
        uploaded = storage.upload_file(
            self._path,
            object_key,
            content_type="application/octet-stream",
        )
        snapshot_key: str | None = None
        if keep_snapshot:
            ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            snapshot_key = f"warehouse/snapshots/warehouse_{ts}.duckdb"
            storage.upload_file(
                self._path,
                snapshot_key,
                content_type="application/octet-stream",
            )
        return {
            "action": "push",
            "db_path": str(self._path),
            "latest": uploaded,
            "snapshot_key": snapshot_key,
        }

    def pull_from_minio(
        self,
        storage: MinioStorageClient,
        *,
        object_key: str = "warehouse/warehouse.duckdb",
    ) -> dict[str, Any]:
        """Download warehouse.duckdb to temp file, verify integrity, and atomically swap."""
        tmp_path = self._path.with_suffix(".duckdb.tmp")
        storage.download_file(object_key, tmp_path)

        # Verify integrity before replacing live warehouse file
        con = duckdb.connect(str(tmp_path), read_only=True)
        try:
            con.execute("SELECT 1").fetchone()
        finally:
            con.close()

        wal_path = Path(f"{self._path}.wal")
        if wal_path.exists():
            wal_path.unlink()

        os.replace(tmp_path, self._path)
        tables = self.list_tables()
        return {
            "action": "pull",
            "db_path": str(self._path),
            "object_key": object_key,
            "table_count": len(tables),
            "tables": tables,
        }

    def rebuild_from_minio(
        self,
        storage: MinioStorageClient,
        *,
        layers: tuple[str, ...] = ("bronze", "silver", "gold"),
    ) -> dict[str, Any]:
        """Rebuild DuckDB tables from all Parquet objects in MinIO layers (conflict-free multi-machine sync)."""
        self.init_warehouse()
        loaded: list[dict[str, Any]] = []

        with tempfile.TemporaryDirectory(prefix="de-rebuild-") as tmp_dir:
            tmp_root = Path(tmp_dir)
            for layer in layers:
                objects = storage.list_objects(prefix=f"{layer}/")
                for obj in objects:
                    key = str(obj["object_key"])
                    if not key.endswith(".parquet"):
                        continue
                    stem = Path(key).stem
                    local_pq = storage.download_file(key, tmp_root / f"{layer}_{stem}.parquet")
                    info = self.load_parquet(
                        parquet_path=local_pq,
                        layer=layer,
                        table_name=stem,
                        source_file=f"minio://{storage.bucket}/{key}",
                        minio_object_key=key,
                    )
                    loaded.append(info)

        self.checkpoint()
        return {
            "action": "rebuild",
            "db_path": str(self._path),
            "tables_loaded": len(loaded),
            "details": loaded,
        }
