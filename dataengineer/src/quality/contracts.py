from __future__ import annotations

import fnmatch
from typing import Any, Literal

from pydantic import BaseModel, Field

RuleType = Literal[
    "not_null",
    "range",
    "regex",
    "accepted_values",
    "unique",
    "row_count_min",
]
RuleSeverity = Literal["error", "warn"]


class QualityRule(BaseModel):
    name: str
    rule_type: RuleType
    column: str | None = None
    severity: RuleSeverity = "error"
    max_failure_ratio: float = Field(default=0.0, ge=0.0, le=1.0)
    min_value: float | None = None
    max_value: float | None = None
    pattern: str | None = None
    allowed_values: list[Any] | None = None
    min_rows: int | None = None


class TableContract(BaseModel):
    name: str
    table_pattern: str
    description: str
    required_columns: list[str] = Field(default_factory=list)
    expected_types: dict[str, str] = Field(default_factory=dict)
    rules: list[QualityRule] = Field(default_factory=list)
    quarantine_bad_rows: bool = True


_LADE_CITIES = ["Shanghai", "Hangzhou", "Chongqing", "Jilin", "Yantai"]
_MMDD_TIME_REGEX = r"^\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}$"


DEFAULT_CONTRACTS: list[TableContract] = [
    TableContract(
        name="lade_delivery_contract",
        table_pattern="delivery_*",
        description="Data quality contract for LaDe-D city delivery tables (WGS84, MM-DD timestamps, 5 cities).",
        required_columns=[
            "order_id",
            "city",
            "courier_id",
            "lng",
            "lat",
            "accept_time",
            "delivery_time",
            "ds",
        ],
        expected_types={
            "order_id": "int64",
            "courier_id": "int64",
            "lng": "float64",
            "lat": "float64",
            "ds": "int64",
        },
        rules=[
            QualityRule(name="min_volume", rule_type="row_count_min", min_rows=10, severity="error"),
            QualityRule(name="order_id_not_null", rule_type="not_null", column="order_id", severity="error"),
            QualityRule(name="accept_time_format", rule_type="regex", column="accept_time", pattern=_MMDD_TIME_REGEX, severity="error"),
            QualityRule(name="delivery_time_format", rule_type="regex", column="delivery_time", pattern=_MMDD_TIME_REGEX, severity="error"),
            QualityRule(name="valid_lade_city", rule_type="accepted_values", column="city", allowed_values=_LADE_CITIES, severity="error"),
            QualityRule(name="lng_wgs84_china_bounds", rule_type="range", column="lng", min_value=105.0, max_value=132.0, severity="warn"),
            QualityRule(name="lat_wgs84_china_bounds", rule_type="range", column="lat", min_value=28.0, max_value=45.5, severity="warn"),
        ],
        quarantine_bad_rows=True,
    ),
    TableContract(
        name="lade_pickup_contract",
        table_pattern="pickup_*",
        description="Data quality contract for LaDe-P city pickup tables including SLA time windows.",
        required_columns=[
            "order_id",
            "city",
            "courier_id",
            "lng",
            "lat",
            "accept_time",
            "pickup_time",
            "time_window_start",
            "time_window_end",
            "ds",
        ],
        expected_types={
            "order_id": "int64",
            "courier_id": "int64",
            "lng": "float64",
            "lat": "float64",
            "ds": "int64",
        },
        rules=[
            QualityRule(name="min_volume", rule_type="row_count_min", min_rows=10, severity="error"),
            QualityRule(name="order_id_not_null", rule_type="not_null", column="order_id", severity="error"),
            QualityRule(name="pickup_time_format", rule_type="regex", column="pickup_time", pattern=_MMDD_TIME_REGEX, severity="error"),
            QualityRule(name="tw_start_format", rule_type="regex", column="time_window_start", pattern=_MMDD_TIME_REGEX, severity="error"),
            QualityRule(name="tw_end_format", rule_type="regex", column="time_window_end", pattern=_MMDD_TIME_REGEX, severity="error"),
            QualityRule(name="valid_lade_city", rule_type="accepted_values", column="city", allowed_values=_LADE_CITIES, severity="error"),
            QualityRule(name="lng_wgs84_china_bounds", rule_type="range", column="lng", min_value=105.0, max_value=132.0, severity="warn"),
            QualityRule(name="lat_wgs84_china_bounds", rule_type="range", column="lat", min_value=28.0, max_value=45.5, severity="warn"),
        ],
        quarantine_bad_rows=True,
    ),
    TableContract(
        name="lade_roads_contract",
        table_pattern="roads",
        description="Data quality contract for LaDe road-network TSV with WKT LINESTRING geometry.",
        required_columns=["osm_id", "city", "geometry"],
        expected_types={"osm_id": "int64"},
        rules=[
            QualityRule(name="min_volume", rule_type="row_count_min", min_rows=1, severity="error"),
            QualityRule(name="osm_id_not_null", rule_type="not_null", column="osm_id", severity="error"),
            QualityRule(
                name="geometry_wkt_format",
                rule_type="regex",
                column="geometry",
                pattern=r"^(LINESTRING|MULTILINESTRING|POLYGON|POINT)\s*\(",
                severity="error",
            ),
        ],
        quarantine_bad_rows=True,
    ),
]


def list_contracts() -> list[TableContract]:
    return list(DEFAULT_CONTRACTS)


def resolve_contract_for_table(table_name: str) -> TableContract | None:
    lower = table_name.strip().lower()
    # Skip five_cities anonymized files from city WGS84 contracts
    if "five_cities" in lower:
        return None
    for contract in DEFAULT_CONTRACTS:
        if fnmatch.fnmatch(lower, contract.table_pattern.lower()):
            return contract
    return None
