from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

DriftKind = Literal[
    "file_type_changed",
    "column_removed",
    "column_added",
    "type_changed",
    "nullability_widened",
    "logical_type_changed",
]


class DriftChange(BaseModel):
    kind: DriftKind
    severity: Literal["breaking", "non_breaking"]
    column: str | None = None
    previous_value: str | None = None
    current_value: str | None = None
    message: str


class SchemaDriftReport(BaseModel):
    table_name: str
    previous_schema_id: str | None = None
    current_schema_id: str | None = None
    has_drift: bool
    has_breaking_drift: bool
    breaking_count: int
    non_breaking_count: int
    changes: list[DriftChange] = Field(default_factory=list)
    summary: str


def detect_schema_drift(
    *,
    table_name: str,
    previous_schema: dict[str, Any] | None,
    current_schema: dict[str, Any],
    previous_schema_id: str | None = None,
    current_schema_id: str | None = None,
) -> SchemaDriftReport:
    """
    Compare newly extracted schema against previous baseline in meta.schema_registry.
    Distinguishes breaking drifts (column removed, physical type changed, file type changed,
    nullability widened) from non-breaking drifts (column added, logical type changed).
    """
    if previous_schema is None:
        return SchemaDriftReport(
            table_name=table_name,
            previous_schema_id=None,
            current_schema_id=current_schema_id,
            has_drift=False,
            has_breaking_drift=False,
            breaking_count=0,
            non_breaking_count=0,
            changes=[],
            summary=f"Baseline schema registered for '{table_name}' (first run, no previous version).",
        )

    changes: list[DriftChange] = []

    prev_meta = previous_schema.get("file_metadata") or {}
    curr_meta = current_schema.get("file_metadata") or {}
    prev_ft = prev_meta.get("canonical_file_type")
    curr_ft = curr_meta.get("canonical_file_type")
    if prev_ft and curr_ft and prev_ft != curr_ft:
        changes.append(
            DriftChange(
                kind="file_type_changed",
                severity="breaking",
                previous_value=str(prev_ft),
                current_value=str(curr_ft),
                message=f"Canonical file type changed from '{prev_ft}' to '{curr_ft}'.",
            )
        )

    prev_cols = {c["name"]: c for c in (previous_schema.get("columns") or [])}
    curr_cols = {c["name"]: c for c in (current_schema.get("columns") or [])}

    for col_name in sorted(set(prev_cols) - set(curr_cols)):
        changes.append(
            DriftChange(
                kind="column_removed",
                severity="breaking",
                column=col_name,
                previous_value=str(prev_cols[col_name].get("normalized_dtype")),
                current_value=None,
                message=f"Column '{col_name}' was removed.",
            )
        )

    for col_name in sorted(set(curr_cols) - set(prev_cols)):
        changes.append(
            DriftChange(
                kind="column_added",
                severity="non_breaking",
                column=col_name,
                previous_value=None,
                current_value=str(curr_cols[col_name].get("normalized_dtype")),
                message=f"New column '{col_name}' ({curr_cols[col_name].get('normalized_dtype')}) was added.",
            )
        )

    for col_name in sorted(set(prev_cols) & set(curr_cols)):
        p = prev_cols[col_name]
        c = curr_cols[col_name]

        p_type = str(p.get("normalized_dtype"))
        c_type = str(c.get("normalized_dtype"))
        if p_type != c_type:
            changes.append(
                DriftChange(
                    kind="type_changed",
                    severity="breaking",
                    column=col_name,
                    previous_value=p_type,
                    current_value=c_type,
                    message=f"Column '{col_name}' physical type changed: {p_type} -> {c_type}.",
                )
            )

        if p.get("nullable") is False and c.get("nullable") is True:
            changes.append(
                DriftChange(
                    kind="nullability_widened",
                    severity="breaking",
                    column=col_name,
                    previous_value="non-null",
                    current_value="nullable",
                    message=f"Column '{col_name}' became nullable (previously non-null).",
                )
            )

        p_log = str(p.get("logical_type"))
        c_log = str(c.get("logical_type"))
        if p_log != c_log and p_log != "empty" and c_log != "empty":
            changes.append(
                DriftChange(
                    kind="logical_type_changed",
                    severity="non_breaking",
                    column=col_name,
                    previous_value=p_log,
                    current_value=c_log,
                    message=f"Column '{col_name}' logical type shifted: {p_log} -> {c_log}.",
                )
            )

    breaking_cnt = sum(1 for ch in changes if ch.severity == "breaking")
    non_breaking_cnt = len(changes) - breaking_cnt
    has_drift = len(changes) > 0
    has_breaking = breaking_cnt > 0

    if not has_drift:
        summary = f"No schema drift detected for '{table_name}'."
    else:
        summary = (
            f"Schema drift detected on '{table_name}': "
            f"{breaking_cnt} breaking, {non_breaking_cnt} non-breaking change(s)."
        )

    return SchemaDriftReport(
        table_name=table_name,
        previous_schema_id=previous_schema_id,
        current_schema_id=current_schema_id,
        has_drift=has_drift,
        has_breaking_drift=has_breaking,
        breaking_count=breaking_cnt,
        non_breaking_count=non_breaking_cnt,
        changes=changes,
        summary=summary,
    )
