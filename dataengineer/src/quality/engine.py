from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path
from typing import Any, Literal

import duckdb
from pydantic import BaseModel, Field

from src.quality.contracts import (
    QualityRule,
    RuleSeverity,
    TableContract,
    resolve_contract_for_table,
)

_SAFE_IDENT = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def _normalize_duckdb_type(raw: str) -> str:
    upper = raw.upper()
    if "BOOL" in upper:
        return "boolean"
    if any(k in upper for k in ("INT", "HUGEINT")):
        return "int64"
    if any(k in upper for k in ("DOUBLE", "FLOAT", "DECIMAL", "REAL")):
        return "float64"
    if "TIMESTAMP" in upper:
        return "datetime"
    if upper == "DATE":
        return "date"
    return "string"


class RuleEvaluationResult(BaseModel):
    rule_name: str
    rule_type: str
    column: str | None = None
    severity: RuleSeverity
    passed: bool
    failed_row_count: int = 0
    failed_ratio: float = 0.0
    detail: str


class QualityGateReport(BaseModel):
    run_id: str
    table_name: str
    schema_name: str
    contract_name: str
    status: Literal["PASS", "WARN", "FAIL"]
    total_rows: int
    passed_rules: int
    failed_rules: int
    quarantined_rows: int
    duration_ms: float
    results: list[RuleEvaluationResult] = Field(default_factory=list)


def _safe_ident(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "_", name.strip().lower())
    if not cleaned or not _SAFE_IDENT.match(cleaned):
        raise ValueError(f"Invalid SQL identifier: {name!r}")
    return cleaned


def _row_violation_predicate(rule: QualityRule) -> tuple[str, list[Any]] | None:
    """Return a SQL WHERE predicate matching BAD rows for row-level rules."""
    if not rule.column:
        return None
    col = f'"{rule.column}"'

    if rule.rule_type == "not_null":
        return f"({col} IS NULL OR TRIM(CAST({col} AS VARCHAR)) = '')", []

    if rule.rule_type == "range":
        clauses: list[str] = []
        params: list[Any] = []
        if rule.min_value is not None:
            clauses.append(f"TRY_CAST({col} AS DOUBLE) < ?")
            params.append(rule.min_value)
        if rule.max_value is not None:
            clauses.append(f"TRY_CAST({col} AS DOUBLE) > ?")
            params.append(rule.max_value)
        if not clauses:
            return None
        return f"({col} IS NOT NULL AND ({' OR '.join(clauses)}))", params

    if rule.rule_type == "regex" and rule.pattern:
        return (
            f"({col} IS NULL OR NOT regexp_matches(CAST({col} AS VARCHAR), ?))",
            [rule.pattern],
        )

    if rule.rule_type == "accepted_values" and rule.allowed_values:
        placeholders = ", ".join(["?"] * len(rule.allowed_values))
        return (
            f"({col} IS NULL OR CAST({col} AS VARCHAR) NOT IN ({placeholders}))",
            [str(v) for v in rule.allowed_values],
        )

    return None


def evaluate_table_contract(
    db_path: str | Path,
    *,
    table_name: str,
    schema_name: str = "bronze",
    contract: TableContract | None = None,
    max_quarantine_rows: int = 5000,
) -> QualityGateReport:
    """
    Evaluate a TableContract against a DuckDB table, quarantine violating rows into
    quarantine.<table_name>, and persist the gate run into meta.quality_runs.
    """
    t0 = time.perf_counter()
    safe_schema = _safe_ident(schema_name)
    safe_table = _safe_ident(table_name)
    fqn = f"{safe_schema}.{safe_table}"

    active_contract = contract or resolve_contract_for_table(safe_table)
    if active_contract is None:
        active_contract = TableContract(
            name="generic_non_empty_contract",
            table_pattern="*",
            description="Fallback contract ensuring table exists and is non-empty.",
            rules=[
                QualityRule(
                    name="table_non_empty",
                    rule_type="row_count_min",
                    min_rows=1,
                    severity="warn",
                )
            ],
            quarantine_bad_rows=False,
        )

    run_id = uuid.uuid4().hex[:12]
    con = duckdb.connect(str(Path(db_path).resolve()))
    results: list[RuleEvaluationResult] = []
    quarantined_rows = 0

    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS meta")
        con.execute("CREATE SCHEMA IF NOT EXISTS quarantine")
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

        # Fetch actual table columns and types
        col_rows = con.execute(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = ? AND table_name = ?
            """,
            [safe_schema, safe_table],
        ).fetchall()
        if not col_rows:
            raise ValueError(f"Table '{fqn}' does not exist in DuckDB warehouse")

        actual_cols = {str(r[0]): _normalize_duckdb_type(str(r[1])) for r in col_rows}
        total_rows = int(con.execute(f"SELECT COUNT(*) FROM {fqn}").fetchone()[0])

        # 1. Check required_columns
        for req_col in active_contract.required_columns:
            exists = req_col in actual_cols
            results.append(
                RuleEvaluationResult(
                    rule_name=f"required_col:{req_col}",
                    rule_type="required_column",
                    column=req_col,
                    severity="error",
                    passed=exists,
                    failed_row_count=0 if exists else total_rows,
                    failed_ratio=0.0 if exists else 1.0,
                    detail="Column present." if exists else f"Required column '{req_col}' is missing.",
                )
            )

        # 2. Check expected_types
        for exp_col, exp_type in active_contract.expected_types.items():
            if exp_col not in actual_cols:
                continue
            actual_t = actual_cols[exp_col]
            matched = actual_t == exp_type
            results.append(
                RuleEvaluationResult(
                    rule_name=f"expected_type:{exp_col}",
                    rule_type="expected_type",
                    column=exp_col,
                    severity="error",
                    passed=matched,
                    detail=(
                        f"Type matches '{exp_type}'."
                        if matched
                        else f"Expected '{exp_type}', got '{actual_t}'."
                    ),
                )
            )

        # 3. Evaluate QualityRules + collect row-level quarantine predicates
        quarantine_queries: list[tuple[str, str, list[Any]]] = []

        for rule in active_contract.rules:
            if rule.rule_type == "row_count_min":
                min_r = rule.min_rows or 1
                passed = total_rows >= min_r
                results.append(
                    RuleEvaluationResult(
                        rule_name=rule.name,
                        rule_type=rule.rule_type,
                        severity=rule.severity,
                        passed=passed,
                        failed_row_count=0 if passed else max(0, min_r - total_rows),
                        detail=f"Row count = {total_rows} (min required = {min_r}).",
                    )
                )
                continue

            if rule.column and rule.column not in actual_cols:
                results.append(
                    RuleEvaluationResult(
                        rule_name=rule.name,
                        rule_type=rule.rule_type,
                        column=rule.column,
                        severity=rule.severity,
                        passed=False,
                        failed_row_count=total_rows,
                        failed_ratio=1.0,
                        detail=f"Column '{rule.column}' missing; cannot evaluate rule.",
                    )
                )
                continue

            if rule.rule_type == "unique" and rule.column:
                col_q = f'"{rule.column}"'
                dup_cnt = int(
                    con.execute(
                        f"SELECT COUNT(*) - COUNT(DISTINCT {col_q}) FROM {fqn}"
                    ).fetchone()[0]
                )
                ratio = round(dup_cnt / max(1, total_rows), 6)
                passed = ratio <= rule.max_failure_ratio
                results.append(
                    RuleEvaluationResult(
                        rule_name=rule.name,
                        rule_type=rule.rule_type,
                        column=rule.column,
                        severity=rule.severity,
                        passed=passed,
                        failed_row_count=dup_cnt,
                        failed_ratio=ratio,
                        detail=f"{dup_cnt} duplicate values ({ratio * 100:.2f}%).",
                    )
                )
                continue

            pred_pack = _row_violation_predicate(rule)
            if pred_pack is None:
                continue
            where_pred, pred_params = pred_pack
            bad_cnt = int(
                con.execute(
                    f"SELECT COUNT(*) FROM {fqn} WHERE {where_pred}",
                    pred_params,
                ).fetchone()[0]
            )
            ratio = round(bad_cnt / max(1, total_rows), 6)
            passed = ratio <= rule.max_failure_ratio
            results.append(
                RuleEvaluationResult(
                    rule_name=rule.name,
                    rule_type=rule.rule_type,
                    column=rule.column,
                    severity=rule.severity,
                    passed=passed,
                    failed_row_count=bad_cnt,
                    failed_ratio=ratio,
                    detail=f"{bad_cnt} violating row(s) ({ratio * 100:.3f}%, max allowed {rule.max_failure_ratio * 100:.2f}%).",
                )
            )
            if bad_cnt > 0 and active_contract.quarantine_bad_rows:
                quarantine_queries.append((rule.name, where_pred, pred_params))

        # 4. Quarantine violating rows into quarantine.<safe_table>
        if quarantine_queries and active_contract.quarantine_bad_rows:
            q_fqn = f"quarantine.{safe_table}"
            con.execute(f"DROP TABLE IF EXISTS {q_fqn}")
            created = False
            remaining_cap = max_quarantine_rows

            for r_name, where_pred, pred_params in quarantine_queries:
                if remaining_cap <= 0:
                    break
                select_sql = (
                    f"SELECT *, ? AS _run_id, ? AS _failed_rule, "
                    f"CURRENT_TIMESTAMP AS _quarantined_at "
                    f"FROM {fqn} WHERE {where_pred} LIMIT {remaining_cap}"
                )
                all_params = [run_id, r_name, *pred_params]
                if not created:
                    con.execute(f"CREATE TABLE {q_fqn} AS {select_sql}", all_params)
                    created = True
                else:
                    con.execute(f"INSERT INTO {q_fqn} {select_sql}", all_params)
                cur_cnt = int(con.execute(f"SELECT COUNT(*) FROM {q_fqn}").fetchone()[0])
                remaining_cap = max(0, max_quarantine_rows - cur_cnt)

            if created:
                quarantined_rows = int(
                    con.execute(f"SELECT COUNT(*) FROM {q_fqn}").fetchone()[0]
                )

        passed_cnt = sum(1 for r in results if r.passed)
        failed_cnt = len(results) - passed_cnt
        has_error_fail = any((not r.passed) and r.severity == "error" for r in results)
        has_warn_fail = any((not r.passed) and r.severity == "warn" for r in results)
        overall_status: Literal["PASS", "WARN", "FAIL"] = (
            "FAIL" if has_error_fail else ("WARN" if has_warn_fail else "PASS")
        )

        duration_ms = round((time.perf_counter() - t0) * 1000, 2)
        report = QualityGateReport(
            run_id=run_id,
            table_name=safe_table,
            schema_name=safe_schema,
            contract_name=active_contract.name,
            status=overall_status,
            total_rows=total_rows,
            passed_rules=passed_cnt,
            failed_rules=failed_cnt,
            quarantined_rows=quarantined_rows,
            duration_ms=duration_ms,
            results=results,
        )

        con.execute(
            """
            INSERT INTO meta.quality_runs (
                run_id, table_name, schema_name, contract_name, status,
                total_rows, passed_rules, failed_rules, quarantined_rows, report_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                run_id,
                safe_table,
                safe_schema,
                active_contract.name,
                overall_status,
                total_rows,
                passed_cnt,
                failed_cnt,
                quarantined_rows,
                json.dumps(report.model_dump(), ensure_ascii=False),
            ],
        )
        return report
    finally:
        con.close()
