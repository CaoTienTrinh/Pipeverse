# Mục đích: Kết nối Data Warehouse đa chế độ (ưu tiên PostgreSQL qua SQLAlchemy, tự động dùng DuckDB khi chạy cục bộ 4GB RAM).

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from dataengineer.common.config_loader import get_storage_path, resolve_repo_path
from dataengineer.common.logger import get_logger


class WarehouseConnection:
    # Lớp kết nối thống nhất SQL cho cả PostgreSQL (môi trường tích hợp Backend) và DuckDB (chạy máy cá nhân)

    def __init__(
        self,
        contract: dict[str, Any],
        *,
        engine_mode: str | None = None,
        duckdb_path_override: str | Path | None = None,
    ) -> None:
        self.contract = contract
        self.logger = get_logger("warehouse.connection")
        mode = (engine_mode or os.getenv("WAREHOUSE_ENGINE", "auto")).strip().lower()
        db_url = os.getenv("DATABASE_URL", "").strip()

        self.backend: str = "duckdb"
        self.pg_engine: Engine | None = None
        self.duck_con: duckdb.DuckDBPyConnection | None = None

        # Thử kết nối PostgreSQL nếu có cấu hình `DATABASE_URL`
        if mode in ("postgresql", "postgres", "auto") and db_url:
            try:
                eng = create_engine(db_url, connect_args={"connect_timeout": 2})
                with eng.connect() as conn:
                    conn.execute(text("SELECT 1"))
                self.pg_engine = eng
                self.backend = "postgresql"
                self.logger.info("Đã kết nối PostgreSQL Data Warehouse.")
            except Exception as exc:
                if mode in ("postgresql", "postgres"):
                    raise
                self.logger.info("Không kết nối được PostgreSQL (%s); chuyển sang DuckDB Warehouse cục bộ.", exc)

        # Khởi tạo DuckDB Warehouse cục bộ kèm giới hạn RAM an toàn (mặc định 512MB)
        if self.backend == "duckdb":
            if duckdb_path_override is not None:
                db_path = Path(duckdb_path_override)
                db_path.parent.mkdir(parents=True, exist_ok=True)
            else:
                db_path = get_storage_path(contract, "duckdb_warehouse_path", create=True)
            mem_limit = str(contract.get("execution_governance", {}).get("duckdb_memory_limit", "512MB"))
            tz_name = str(contract.get("execution_governance", {}).get("timezone", "Asia/Shanghai"))
            self.duck_con = duckdb.connect(str(db_path))
            self.duck_con.execute(f"SET memory_limit = '{mem_limit}';")
            self.duck_con.execute(f"SET TimeZone = '{tz_name}';")
            self.duckdb_path = db_path

    def execute_script(self, sql_script: str) -> None:
        # Thực thi chuỗi lệnh SQL (bỏ qua các khối chỉ chứa dòng ghi chú `--`)
        if self.backend == "postgresql" and self.pg_engine is not None:
            with self.pg_engine.begin() as conn:
                for raw_stmt in sql_script.split(";"):
                    active_lines = [
                        ln for ln in raw_stmt.splitlines() if ln.strip() and not ln.strip().startswith("--")
                    ]
                    if active_lines:
                        conn.execute(text(raw_stmt.strip()))
        elif self.duck_con is not None:
            self.duck_con.execute(sql_script)

    def execute_sql_file(self, rel_or_abs_path: str | Path) -> None:
        # Đọc và thực thi file `.sql` từ thư mục dự án
        path = resolve_repo_path(rel_or_abs_path)
        self.execute_script(path.read_text(encoding="utf-8"))

    def query_df(self, sql: str) -> pd.DataFrame:
        # Truy vấn SQL và trả kết quả về dạng DataFrame
        if self.backend == "postgresql" and self.pg_engine is not None:
            with self.pg_engine.connect() as conn:
                return pd.read_sql_query(text(sql), conn)
        assert self.duck_con is not None
        return self.duck_con.execute(sql).df()

    def query_scalar(self, sql: str) -> Any:
        # Lấy giá trị đơn lẻ đầu tiên của câu truy vấn (vd: `SELECT COUNT(*)`)
        df = self.query_df(sql)
        return df.iloc[0, 0] if not df.empty else None

    def upsert_dataframe(
        self,
        df: pd.DataFrame,
        *,
        target_schema: str,
        target_table: str,
        pk_cols: list[str],
        staging_table: str | None = None,
    ) -> dict[str, int]:
        # Nạp chống trùng lặp qua bảng trung gian `staging` bằng `ON CONFLICT (pk) DO UPDATE` trong 1 transaction (AC-08, AC-14)
        if df.empty:
            total_now = int(self.query_scalar(f"SELECT COUNT(*) FROM {target_schema}.{target_table}") or 0)
            return {"valid": 0, "inserted": 0, "updated": 0, "total_after": total_now}

        cols = list(df.columns)
        col_list = ", ".join(cols)
        pk_list = ", ".join(pk_cols)
        non_pk_cols = [c for c in cols if c not in pk_cols]
        conflict_action = (
            "DO UPDATE SET " + ", ".join(f"{c} = EXCLUDED.{c}" for c in non_pk_cols)
            if non_pk_cols
            else "DO NOTHING"
        )

        full_target = f"{target_schema}.{target_table}"
        stg_name = staging_table or f"stg_{target_table}"
        full_stg = f"staging.{stg_name}"

        before_count = int(self.query_scalar(f"SELECT COUNT(*) FROM {full_target}") or 0)

        if self.backend == "postgresql" and self.pg_engine is not None:
            with self.pg_engine.begin() as conn:
                conn.execute(text(f"DELETE FROM {full_stg}"))
                df.to_sql(stg_name, conn, schema="staging", if_exists="append", index=False, method="multi", chunksize=2000)
                upsert_sql = f"""
                    INSERT INTO {full_target} ({col_list})
                    SELECT {col_list} FROM {full_stg}
                    ON CONFLICT ({pk_list}) {conflict_action}
                """
                conn.execute(text(upsert_sql))
                conn.execute(text(f"DELETE FROM {full_stg}"))
        else:
            assert self.duck_con is not None
            self.duck_con.execute("BEGIN TRANSACTION;")
            try:
                self.duck_con.register("_incoming_df", df)
                self.duck_con.execute(f"DELETE FROM {full_stg};")
                self.duck_con.execute(f"INSERT INTO {full_stg} ({col_list}) SELECT {col_list} FROM _incoming_df;")
                upsert_sql = f"""
                    INSERT INTO {full_target} ({col_list})
                    SELECT {col_list} FROM {full_stg}
                    ON CONFLICT ({pk_list}) {conflict_action};
                """
                self.duck_con.execute(upsert_sql)
                self.duck_con.execute(f"DELETE FROM {full_stg};")
                self.duck_con.unregister("_incoming_df")
                self.duck_con.execute("COMMIT;")
            except Exception:
                self.duck_con.execute("ROLLBACK;")
                raise

        after_count = int(self.query_scalar(f"SELECT COUNT(*) FROM {full_target}") or 0)
        inserted = max(0, after_count - before_count)
        updated = max(0, len(df) - inserted)
        return {
            "valid": len(df),
            "inserted": inserted,
            "updated": updated,
            "total_after": after_count,
        }

    def close(self) -> None:
        # Đóng kết nối an toàn, giải phóng khóa file DuckDB hoặc connection pool PostgreSQL
        if self.duck_con is not None:
            self.duck_con.close()
            self.duck_con = None
        if self.pg_engine is not None:
            self.pg_engine.dispose()
            self.pg_engine = None
