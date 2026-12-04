from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

ColumnSemanticType = Literal[
    "numeric",
    "categorical",
    "ordinal",
    "datetime",
    "text",
    "geo",
    "id",
    "boolean",
]

ColumnSubType = Literal[
    "integer",
    "float",
    "currency",
    "percentage",
    "duration",
    "nominal",
    "likert",
    "level",
    "binary",
    "date",
    "time",
    "datetime",
    "free_text",
    "coordinate",
    "admin_area",
    "identifier",
]

DatasetKind = Literal[
    "tabular",
    "timeseries",
    "tabular_timeseries",
    "survey",
    "event_log",
    "text",
    "geo",
]

WarningCode = Literal[
    "high_missing",
    "duplicate_rows",
    "constant_column",
    "outliers_detected",
    "suspected_id",
]

JobType = Literal["ingest", "clean", "analysis", "collect", "ping"]
JobStatus = Literal["queued", "running", "completed", "failed"]
ComponentHealthStatus = Literal["ok", "degraded", "error"]
ChartType = Literal[
    "histogram",
    "boxplot",
    "bar",
    "timeseries",
    "scatter",
    "heatmap",
    "treemap",
    "donut",
    "likert",
    "qqplot",
    "missing_matrix",
]
ChartKindRequest = Literal[
    "auto",
    "histogram",
    "boxplot",
    "bar",
    "timeseries",
    "scatter",
    "heatmap",
    "treemap",
    "donut",
    "likert",
    "qqplot",
    "missing_matrix",
]


class SparklineHistogram(BaseModel):
    kind: Literal["histogram"] = "histogram"
    counts: list[int]


class SparklineBarItem(BaseModel):
    label: str
    count: int
    ratio: float


class SparklineBar(BaseModel):
    kind: Literal["bar"] = "bar"
    bars: list[SparklineBarItem]


class SparklineTimeseries(BaseModel):
    kind: Literal["timeseries"] = "timeseries"
    points: list[int]


ColumnSparkline = SparklineHistogram | SparklineBar | SparklineTimeseries


class ColumnProfile(BaseModel):
    name: str
    type: ColumnSemanticType
    sub_type: ColumnSubType | None = None
    unit: str | None = None
    missing: float = Field(ge=0.0, le=1.0)
    unique: int | None = Field(default=None, ge=0)
    unique_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    min: str | float | int | None = None
    max: str | float | int | None = None
    stats: dict[str, float | int | str | None] | None = None
    outliers: int | None = Field(default=None, ge=0)
    top: list[tuple[str, int]] | None = None
    sparkline: ColumnSparkline | None = None


class ProfileWarning(BaseModel):
    code: WarningCode
    column: str | None = None
    ratio: float | None = None
    count: int | None = Field(default=None)
    message: str | None = None


class SuggestedPack(BaseModel):
    pack: str
    score: float = Field(ge=0.0, le=1.0)


class TimeRange(BaseModel):
    column: str
    min: str
    max: str


class DatasetProfile(BaseModel):
    dataset_kind: DatasetKind
    rows: int = Field(ge=0)
    cols: int = Field(ge=0)
    size_bytes: int | None = Field(default=None, ge=0)
    time_range: TimeRange | None = None
    columns: list[ColumnProfile]
    warnings: list[ProfileWarning] = Field(default_factory=list)
    suggested_packs: list[SuggestedPack] = Field(default_factory=list)


class CreateInternalJobRequest(BaseModel):
    job_id: str
    workspace_id: str
    type: JobType
    dataset_version_id: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)


class JobAcceptedResponse(BaseModel):
    job_id: str
    arq_job_id: str | None = None
    status: JobStatus


class JobCallbackPayload(BaseModel):
    job_id: str
    workspace_id: str
    status: Literal["completed", "failed"]
    result_path: str | None = None
    metadata: dict[str, Any] | None = None
    error: str | None = None


class ChartOptions(BaseModel):
    topN: int = Field(default=12, ge=3, le=50)
    bins: int | Literal["auto"] = "auto"
    resample: Literal["auto", "hour", "day", "week", "month"] = "auto"


class InternalChartRequest(BaseModel):
    workspace_id: str
    parquet_path: str
    kind: ChartKindRequest = "auto"
    columns: list[str] = Field(default_factory=list, max_length=12)
    column_types: dict[str, ColumnSemanticType] = Field(default_factory=dict)
    column_sub_types: dict[str, ColumnSubType] = Field(default_factory=dict)
    filters: list[dict[str, Any]] = Field(default_factory=list)
    options: ChartOptions = Field(default_factory=ChartOptions)


class ChartColumnInfo(BaseModel):
    name: str
    kind: ColumnSemanticType
    unit: str | None = None


class ChartMeta(BaseModel):
    rowsUsed: int
    sampled: bool = False


class ChartHints(BaseModel):
    scale: Literal["linear", "log"] | None = None
    reason: str | None = None


class ChartPayloadModel(BaseModel):
    type: ChartType
    version: Literal[1] = 1
    title: str
    subtitle: str | None = None
    columns: list[ChartColumnInfo]
    data: dict[str, Any]
    stats: dict[str, Any]
    meta: ChartMeta
    hints: ChartHints | None = None


VisualBoardSection = Literal["overview", "relationships", "distributions"]


class InternalVisualBoardRequest(BaseModel):
    workspace_id: str
    parquet_path: str
    column_types: dict[str, ColumnSemanticType] = Field(default_factory=dict)
    column_sub_types: dict[str, ColumnSubType] = Field(default_factory=dict)


class VisualBoardItemModel(BaseModel):
    id: str
    section: VisualBoardSection
    span: Literal[1, 2] = 1
    columnRef: str | None = None
    payload: ChartPayloadModel


class VisualBoardResponseModel(BaseModel):
    generatedAt: str
    totalCharts: int
    totalColumnsCovered: int
    datasetCols: int
    items: list[VisualBoardItemModel]


CleaningActionType = Literal[
    "drop_duplicates",
    "fill_missing",
    "handle_outliers",
    "normalize_column",
    "drop_columns",
]

CleaningStrategy = Literal[
    "mean",
    "median",
    "mode",
    "forward_fill",
    "constant",
    "drop_rows",
    "clip_iqr",
    "remove_iqr",
    "trim",
    "lowercase",
    "uppercase",
    "cast_numeric",
    "cast_datetime",
]


class CleaningStepModel(BaseModel):
    action: CleaningActionType
    column: str | None = None
    columns: list[str] | None = None
    strategy: CleaningStrategy | None = None
    constantValue: str | float | int | bool | None = None


class CleaningExecutionReport(BaseModel):
    steps: list[CleaningStepModel]
    note: str | None = None
    rowsBefore: int
    rowsAfter: int
    colsBefore: int
    colsAfter: int


class BusinessColumnMapping(BaseModel):
    revenueColumn: str | None = None
    timeColumn: str | None = None
    productColumn: str | None = None
    customerColumn: str | None = None
    quantityColumn: str | None = None


class InternalBusinessAnalysisRequest(BaseModel):
    workspace_id: str
    parquet_path: str
    column_types: dict[str, ColumnSemanticType] = Field(default_factory=dict)
    column_sub_types: dict[str, ColumnSubType] = Field(default_factory=dict)
    mapping: BusinessColumnMapping | None = None


class ComponentCheck(BaseModel):
    status: ComponentHealthStatus
    latency_ms: float | None = None
    detail: str | None = None


class HealthCheckResponse(BaseModel):
    status: ComponentHealthStatus
    service: str
    version: str = "0.1.0"
    timestamp: datetime
    checks: dict[str, ComponentCheck]


class AnalyzerDescriptor(BaseModel):
    id: str
    name: str
    description: str
    params_schema: dict[str, Any] = Field(default_factory=dict)


class DomainPackDescriptor(BaseModel):
    id: str
    name: str
    description: str
    analyzers: list[AnalyzerDescriptor] = Field(default_factory=list)


class InternalDescribeStatsRequest(BaseModel):
    workspace_id: str
    parquet_path: str
    columns: list[str] | None = None
    column_types: dict[str, ColumnSemanticType] = Field(default_factory=dict)
    column_sub_types: dict[str, ColumnSubType] = Field(default_factory=dict)


class InternalCompareGroupsRequest(BaseModel):
    workspace_id: str
    parquet_path: str
    value_column: str
    group_column: str
    test: Literal["auto", "ttest", "anova", "mannwhitney", "kruskal"] = "auto"
    alpha: float = Field(default=0.05, gt=0.0, lt=0.5)
    column_types: dict[str, ColumnSemanticType] = Field(default_factory=dict)
    column_sub_types: dict[str, ColumnSubType] = Field(default_factory=dict)


class InternalCorrelateRequest(BaseModel):
    workspace_id: str
    parquet_path: str
    x_column: str | None = None
    y_column: str | None = None
    columns: list[str] | None = None
    method: Literal["auto", "pearson", "spearman"] = "auto"
    alpha: float = Field(default=0.05, gt=0.0, lt=0.5)
    column_types: dict[str, ColumnSemanticType] = Field(default_factory=dict)
    column_sub_types: dict[str, ColumnSubType] = Field(default_factory=dict)


class InternalAnomalyRequest(BaseModel):
    workspace_id: str
    parquet_path: str
    value_column: str
    time_column: str | None = None
    label_columns: list[str] | None = None
    method: Literal["auto", "mad_zscore", "iqr", "rolling_zscore"] = "auto"
    sensitivity: float | None = Field(default=None, gt=0.1, le=20.0)
    max_anomalies: int = Field(default=25, ge=1, le=100)
    column_types: dict[str, ColumnSemanticType] = Field(default_factory=dict)
    column_sub_types: dict[str, ColumnSubType] = Field(default_factory=dict)


class InternalSuggestCleaningRequest(BaseModel):
    workspace_id: str
    parquet_path: str
    profile: dict[str, Any] | None = None


class InternalMaterializeCatalogRequest(BaseModel):
    workspace_id: str
    slug: str
    parquet_path: str
    profile_path: str
