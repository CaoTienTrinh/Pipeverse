"""Task 6 — Data Validation Gate separating Record Quarantine vs Batch Failure (AC-07)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from dataengineer.quality.reports import QualityReporter
from .business_rules import check_business_rules
from .required_fields import check_required_fields
from .schema_check import check_target_schema
from .type_format_check import check_types_and_formats
from .unique_check import check_primary_key_uniqueness


@dataclass
class ValidationOutcome:
    valid_df: pd.DataFrame
    invalid_df: pd.DataFrame
    rule_summaries: list[dict[str, Any]]
    batch_passed: bool
    critical_fail_rate: float
    error_summary: str | None = None


def validate_dataset(
    df: pd.DataFrame,
    *,
    dataset_type: str,
    schema_cfg: dict[str, Any],
    rules_cfg: dict[str, Any],
    contract: dict[str, Any],
    run_id: str,
    batch_id: str,
) -> ValidationOutcome:
    del run_id
    table_name = str(schema_cfg.get("table_name", dataset_type))
    threshold = float(
        rules_cfg.get(
            "batch_fail_threshold",
            contract.get("execution_governance", {}).get("default_batch_fail_threshold", 0.05),
        )
    )

    ok_schema, missing_cols = check_target_schema(df, schema_cfg)
    rule_summaries: list[dict[str, Any]] = [
        QualityReporter.build_rule_summary(
            batch_id=batch_id,
            table_name=table_name,
            rule_name="SCHEMA_CHECK",
            rows_checked=max(len(df), 1),
            rows_failed=0 if ok_schema else max(len(df), 1),
        )
    ]
    if not ok_schema:
        return ValidationOutcome(
            valid_df=pd.DataFrame(),
            invalid_df=df.copy(),
            rule_summaries=rule_summaries,
            batch_passed=False,
            critical_fail_rate=1.0,
            error_summary=f"Missing target schema columns: {missing_cols}",
        )

    total_rows = len(df)
    if total_rows == 0:
        return ValidationOutcome(
            valid_df=df.copy(),
            invalid_df=pd.DataFrame(),
            rule_summaries=rule_summaries,
            batch_passed=False,
            critical_fail_rate=1.0,
            error_summary="Empty dataset reached validation stage",
        )

    work = df.copy()
    invalid_parts: list[pd.DataFrame] = []

    checks = [
        ("REQUIRED_FIELDS", lambda d: check_required_fields(d, schema_cfg)),
        ("TYPE_FORMAT_CHECK", lambda d: check_types_and_formats(d, schema_cfg)),
        ("PRIMARY_KEY_UNIQUE", lambda d: check_primary_key_uniqueness(d, schema_cfg)),
        ("BUSINESS_RULES", lambda d: check_business_rules(d, dataset_type, rules_cfg, contract)),
    ]

    for rule_name, fn in checks:
        checked_n = len(work)
        work, bad_df = fn(work)
        failed_n = len(bad_df)
        rule_summaries.append(
            QualityReporter.build_rule_summary(
                batch_id=batch_id,
                table_name=table_name,
                rule_name=rule_name,
                rows_checked=checked_n,
                rows_failed=failed_n,
            )
        )
        if not bad_df.empty:
            bad_df = bad_df.copy()
            if "_rule_violated" not in bad_df.columns:
                bad_df["_rule_violated"] = rule_name
            invalid_parts.append(bad_df)

    invalid_df = pd.concat(invalid_parts, ignore_index=True) if invalid_parts else pd.DataFrame()
    fail_rate = round(len(invalid_df) / total_rows, 6)
    batch_passed = (len(work) > 0) and (fail_rate <= threshold)
    err_msg = (
        None
        if batch_passed
        else f"Batch failed validation: fail_rate={fail_rate:.2%} exceeds threshold={threshold:.2%} (valid={len(work)})"
    )

    return ValidationOutcome(
        valid_df=work.reset_index(drop=True),
        invalid_df=invalid_df,
        rule_summaries=rule_summaries,
        batch_passed=batch_passed,
        critical_fail_rate=fail_rate,
        error_summary=err_msg,
    )
