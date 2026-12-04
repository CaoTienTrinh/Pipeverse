export type IngestFormat = 'csv' | 'tsv' | 'xlsx' | 'json' | 'parquet' | 'api';

export type ColumnSemanticType =
  | 'numeric'
  | 'categorical'
  | 'ordinal'
  | 'datetime'
  | 'text'
  | 'geo'
  | 'id'
  | 'boolean';

export type NumericSubType =
  | 'integer'
  | 'float'
  | 'currency'
  | 'percentage'
  | 'duration';
export type OrdinalSubType = 'likert' | 'level';
export type DatetimeSubType = 'date' | 'time' | 'datetime';
export type GeoSubType = 'coordinate' | 'admin_area';

export type ColumnSubType =
  | NumericSubType
  | OrdinalSubType
  | DatetimeSubType
  | GeoSubType
  | 'nominal'
  | 'binary'
  | 'free_text'
  | 'identifier';

export type DatasetKind =
  | 'tabular'
  | 'timeseries'
  | 'tabular_timeseries'
  | 'survey'
  | 'event_log'
  | 'text'
  | 'geo';

export type WarningCode =
  | 'high_missing'
  | 'duplicate_rows'
  | 'constant_column'
  | 'outliers_detected'
  | 'suspected_id';

export type ColumnSparkline =
  | {
      kind: 'histogram';
      counts: number[];
    }
  | {
      kind: 'bar';
      bars: Array<{ label: string; count: number; ratio: number }>;
    }
  | {
      kind: 'timeseries';
      points: number[];
    };

export interface ColumnProfile {
  name: string;
  type: ColumnSemanticType;
  sub_type?: ColumnSubType | null;
  unit?: string | null;
  missing: number;
  unique?: number;
  unique_ratio?: number;
  min?: string | number | null;
  max?: string | number | null;
  stats?: Record<string, number | string | null>;
  outliers?: number;
  top?: Array<[string, number]>;
  sparkline?: ColumnSparkline | null;
}

export interface ProfileWarning {
  code: WarningCode;
  column?: string | null;
  ratio?: number | null;
  count?: number | null;
  message?: string | null;
}

export interface SuggestedPack {
  pack: string;
  score: number;
}

export interface DatasetProfile {
  dataset_kind: DatasetKind;
  rows: number;
  cols: number;
  size_bytes?: number;
  time_range?: {
    column: string;
    min: string;
    max: string;
  } | null;
  columns: ColumnProfile[];
  warnings: ProfileWarning[];
  suggested_packs: SuggestedPack[];
}

export type JobType = 'ingest' | 'clean' | 'analysis' | 'collect' | 'ping';
export type JobStatus = 'queued' | 'running' | 'completed' | 'failed';

export interface CreateInternalJobRequest {
  job_id: string;
  workspace_id: string;
  type: JobType;
  dataset_version_id?: string | null;
  params: Record<string, unknown>;
}

export interface JobAcceptedResponse {
  job_id: string;
  arq_job_id?: string | null;
  status: JobStatus;
}

export interface JobCallbackPayload {
  job_id: string;
  workspace_id: string;
  status: 'completed' | 'failed';
  result_path?: string | null;
  metadata?: Record<string, unknown> | null;
  error?: string | null;
}

// ============================================================================
// D3 Visual Layer Contracts
// ============================================================================

export type ChartType =
  | 'histogram'
  | 'boxplot'
  | 'bar'
  | 'timeseries'
  | 'scatter'
  | 'heatmap'
  | 'treemap'
  | 'donut'
  | 'likert'
  | 'qqplot'
  | 'missing_matrix';

export type ChartKindRequest = 'auto' | ChartType;

export interface ChartOptions {
  topN?: number;
  bins?: number | 'auto';
  resample?: 'auto' | 'hour' | 'day' | 'week' | 'month';
}

export interface ChartRequest {
  kind: ChartKindRequest;
  columns: string[];
  filters?: Array<Record<string, unknown>>;
  options?: ChartOptions;
}

export interface ChartColumnInfo {
  name: string;
  kind: ColumnSemanticType;
  unit?: string | null;
}

export interface ChartMeta {
  rowsUsed: number;
  sampled: boolean;
}

export interface ChartHints {
  scale?: 'linear' | 'log' | null;
  reason?: string | null;
}

interface BaseChartPayload<TType extends ChartType, TData, TStats> {
  type: TType;
  version: 1;
  title: string;
  subtitle?: string | null;
  columns: ChartColumnInfo[];
  data: TData;
  stats: TStats;
  meta: ChartMeta;
  hints?: ChartHints;
}

export interface HistogramBin {
  x0: number;
  x1: number;
  count: number;
}

export interface HistogramStats {
  count: number;
  missing: number;
  min: number;
  max: number;
  mean: number;
  median: number;
  std: number;
  p05: number;
  p95: number;
  skew: number;
}

export type HistogramPayload = BaseChartPayload<
  'histogram',
  { bins: HistogramBin[] },
  HistogramStats
>;

export interface BoxPlotGroup {
  group: string;
  count: number;
  q1: number;
  median: number;
  q3: number;
  whiskerLow: number;
  whiskerHigh: number;
  outliers: number[];
  totalOutliers: number;
}

export interface BoxPlotStats {
  count: number;
  missing: number;
  groupCount: number;
}

export type BoxPlotPayload = BaseChartPayload<
  'boxplot',
  { groups: BoxPlotGroup[] },
  BoxPlotStats
>;

export interface BarChartItem {
  label: string;
  count: number;
  ratio: number;
  isOther?: boolean;
}

export interface BarChartStats {
  count: number;
  missing: number;
  unique: number;
}

export type BarChartPayload = BaseChartPayload<
  'bar',
  { items: BarChartItem[] },
  BarChartStats
>;

export interface TimeSeriesPoint {
  t: string;
  value: number | null;
}

export interface TimeSeriesStats {
  count: number;
  missing: number;
  minDate: string;
  maxDate: string;
  metric: 'count' | 'sum';
}

export type TimeSeriesPayload = BaseChartPayload<
  'timeseries',
  { interval: string; points: TimeSeriesPoint[] },
  TimeSeriesStats
>;

export interface ScatterPoint {
  x: number;
  y: number;
  group?: string | null;
  rowIndex?: number;
}

export interface ScatterDensityBin {
  x0: number;
  x1: number;
  y0: number;
  y1: number;
  count: number;
}

export interface ScatterRegressionLine {
  slope: number;
  intercept: number;
  xMin: number;
  xMax: number;
}

export interface ScatterStats {
  count: number;
  missing: number;
  pearsonR: number;
  spearmanRho: number;
  rSquared: number;
}

export type ScatterPayload = BaseChartPayload<
  'scatter',
  {
    points: ScatterPoint[];
    densityBins?: ScatterDensityBin[];
    regression?: ScatterRegressionLine | null;
  },
  ScatterStats
>;

export interface HeatmapCell {
  x: string;
  y: string;
  value: number;
  count: number;
}

export interface HeatmapStats {
  count: number;
  missing: number;
  minValue: number;
  maxValue: number;
  metric: 'pearson' | 'count' | 'mean';
}

export type HeatmapPayload = BaseChartPayload<
  'heatmap',
  {
    mode: 'correlation' | 'crosstab';
    xLabels: string[];
    yLabels: string[];
    cells: HeatmapCell[];
  },
  HeatmapStats
>;

export interface TreemapNode {
  name: string;
  value?: number;
  children?: TreemapNode[];
}

export interface TreemapStats {
  count: number;
  missing: number;
  leafCount: number;
  totalValue: number;
  metric: 'count' | 'sum';
}

export type TreemapPayload = BaseChartPayload<
  'treemap',
  { root: TreemapNode },
  TreemapStats
>;

export interface DonutSlice {
  label: string;
  value: number;
  ratio: number;
  isOther?: boolean;
}

export interface DonutStats {
  count: number;
  missing: number;
  unique: number;
  totalValue: number;
  metric: 'count' | 'sum';
}

export type DonutPayload = BaseChartPayload<
  'donut',
  { slices: DonutSlice[] },
  DonutStats
>;

export interface LikertSegment {
  category: string;
  count: number;
  ratio: number;
}

export interface LikertItem {
  question: string;
  total: number;
  netAgreement: number;
  segments: LikertSegment[];
}

export interface LikertStats {
  questionCount: number;
  rowsUsed: number;
}

export type LikertPayload = BaseChartPayload<
  'likert',
  {
    categories: string[];
    neutralIndex: number | null;
    items: LikertItem[];
  },
  LikertStats
>;

export interface QQPlotPoint {
  theoretical: number;
  sample: number;
}

export interface QQPlotLine {
  slope: number;
  intercept: number;
  minTheoretical: number;
  maxTheoretical: number;
}

export interface QQPlotStats {
  count: number;
  missing: number;
  mean: number;
  std: number;
  skew: number;
  kurtosis: number;
}

export type QQPlotPayload = BaseChartPayload<
  'qqplot',
  {
    points: QQPlotPoint[];
    line: QQPlotLine;
  },
  QQPlotStats
>;

export interface MissingMatrixColumnSummary {
  name: string;
  missingCount: number;
  missingRatio: number;
}

export interface MissingMatrixStats {
  totalRows: number;
  totalCols: number;
  rowsWithAnyMissing: number;
  overallMissingRatio: number;
}

export type MissingMatrixPayload = BaseChartPayload<
  'missing_matrix',
  {
    columns: MissingMatrixColumnSummary[];
    rowBands: number;
    rowSpan: number;
    grid: number[][];
  },
  MissingMatrixStats
>;

export type ChartPayload =
  | HistogramPayload
  | BoxPlotPayload
  | BarChartPayload
  | TimeSeriesPayload
  | ScatterPayload
  | HeatmapPayload
  | TreemapPayload
  | DonutPayload
  | LikertPayload
  | QQPlotPayload
  | MissingMatrixPayload;

export type VisualBoardSection =
  | 'overview'
  | 'relationships'
  | 'distributions';

export interface VisualBoardItem {
  id: string;
  section: VisualBoardSection;
  span?: 1 | 2;
  columnRef?: string | null;
  payload: ChartPayload;
}

export interface VisualBoardResponse {
  generatedAt: string;
  totalCharts: number;
  totalColumnsCovered: number;
  datasetCols: number;
  items: VisualBoardItem[];
}

// ============================================================================
// UC4: Guided Data Cleaning & Immutable Versioning Contracts
// ============================================================================

export type CleaningActionType =
  | 'drop_duplicates'
  | 'fill_missing'
  | 'handle_outliers'
  | 'normalize_column'
  | 'drop_columns';

export type FillMissingStrategy =
  | 'mean'
  | 'median'
  | 'mode'
  | 'forward_fill'
  | 'constant'
  | 'drop_rows';

export type OutlierStrategy = 'clip_iqr' | 'remove_iqr';

export type NormalizeStrategy =
  | 'trim'
  | 'lowercase'
  | 'uppercase'
  | 'cast_numeric'
  | 'cast_datetime';

export type CleaningStrategy =
  | FillMissingStrategy
  | OutlierStrategy
  | NormalizeStrategy;

export interface CleaningStep {
  action: CleaningActionType;
  column?: string;
  columns?: string[];
  strategy?: CleaningStrategy;
  constantValue?: string | number | boolean;
}

export interface CleanDatasetRequest {
  steps: CleaningStep[];
  note?: string;
}

export interface CleaningExecutionReport {
  steps: CleaningStep[];
  note?: string | null;
  rowsBefore: number;
  rowsAfter: number;
  colsBefore: number;
  colsAfter: number;
}

export interface DatasetVersionItem {
  id: string;
  versionNumber: number;
  parentVersionId: string | null;
  isCurrent: boolean;
  rows: number | null;
  cols: number | null;
  sizeBytes: number | null;
  createdByStep: CleaningExecutionReport | null;
  createdAt: string;
}

// ============================================================================
// Business Analyst Contracts (UC5 / UC7 — Retail & SMB Analytics)
// ============================================================================

export interface BusinessColumnMapping {
  revenueColumn?: string | null;
  timeColumn?: string | null;
  productColumn?: string | null;
  customerColumn?: string | null;
  quantityColumn?: string | null;
}

export interface BusinessKpis {
  totalRevenue: number | null;
  currencyUnit: string | null;
  totalOrders: number;
  avgOrderValue: number | null;
  uniqueCustomers: number | null;
  periodGrowthPct: number | null;
}

export interface ParetoProductItem {
  name: string;
  revenue: number;
  orders: number;
  share: number;
  cumulativeShare: number;
}

export interface BusinessTopProducts {
  pareto80Count: number;
  totalProducts: number;
  items: ParetoProductItem[];
  chart: BarChartPayload;
  treemapChart?: TreemapPayload | null;
}

export interface WeekdaySalesItem {
  weekday: string;
  revenue: number;
  orders: number;
}

export interface BusinessTimeRhythm {
  bestWeekday: string | null;
  peakHour: number | null;
  bestPeriod: string | null;
  weekdayBreakdown: WeekdaySalesItem[];
  chart?: TimeSeriesPayload | null;
}

export interface RfmSegmentSummary {
  segment: string;
  count: number;
  share: number;
  avgSpend: number;
}

export interface AtRiskCustomerItem {
  customerId: string;
  lastSeenDays: number;
  orders: number;
  totalSpend: number;
}

export interface BusinessCustomerRfm {
  segments: RfmSegmentSummary[];
  atRiskCustomers: AtRiskCustomerItem[];
  segmentChart?: DonutPayload | null;
}

export interface BusinessAnalysisReport {
  analysisId?: string;
  generatedAt: string;
  datasetKind: DatasetKind;
  appliedMapping: BusinessColumnMapping;
  kpis: BusinessKpis;
  insights: string[];
  topProducts: BusinessTopProducts | null;
  timeRhythm: BusinessTimeRhythm | null;
  customerRfm: BusinessCustomerRfm | null;
}

// ============================================================================
// Health & Domain Packs
// ============================================================================

export type ComponentHealthStatus = 'ok' | 'degraded' | 'error';

export interface ComponentCheck {
  status: ComponentHealthStatus;
  latency_ms?: number | null;
  detail?: string | null;
}

export interface HealthCheckResponse {
  status: ComponentHealthStatus;
  service: string;
  version?: string;
  timestamp: string;
  checks: Record<string, ComponentCheck>;
}

export interface AnalyzerDescriptor {
  id: string;
  name: string;
  description: string;
  params_schema: Record<string, unknown>;
}

export interface DomainPackDescriptor {
  id: string;
  name: string;
  description: string;
  analyzers: AnalyzerDescriptor[];
}

export const INTERNAL_AUTH_HEADERS = {
  TIMESTAMP: 'x-service-timestamp',
  SIGNATURE: 'x-service-signature',
  WORKSPACE_ID: 'x-workspace-id',
} as const;

// ============================================================================
// Data Catalog v1 Contracts
// ============================================================================

export type CatalogCategory = 'domain_demo' | 'public_benchmark' | 'reference';

export type CatalogUpdateFrequency = 'static' | 'daily' | 'monthly' | 'annual';

export interface CatalogColumnDictionaryItem {
  name: string;
  semanticType: ColumnSemanticType;
  subType?: ColumnSubType | null;
  unit?: string | null;
  description: string;
  example?: string | number | boolean | null;
}

export interface CatalogDatasetItem {
  slug: string;
  name: string;
  category: CatalogCategory;
  domain: string;
  datasetKind: DatasetKind;
  summary: string;
  description: string;
  sourceName: string;
  sourceUrl?: string | null;
  license: string;
  updateFrequency: CatalogUpdateFrequency;
  coverageTemporal?: string | null;
  coverageGeo?: string | null;
  rows: number;
  cols: number;
  lastUpdatedAt: string;
  tags: string[];
  recommendedTools: string[];
  columnDictionary: CatalogColumnDictionaryItem[];
}

export interface ImportCatalogDatasetResponse {
  datasetId: string;
  datasetVersionId: string;
  slug: string;
  name: string;
  rows: number;
  cols: number;
  sizeBytes: number;
}

// ============================================================================
// UC5 Core: Statistical Testing, Correlation & Anomaly Detection Contracts
// ============================================================================

export type GroupComparisonTestRequest =
  | 'auto'
  | 'ttest'
  | 'anova'
  | 'mannwhitney'
  | 'kruskal';

export type ExecutedComparisonTest =
  | 'welch_ttest'
  | 'anova_oneway'
  | 'mannwhitney_u'
  | 'kruskal_wallis';

export type EffectSizeMagnitude =
  | 'negligible'
  | 'small'
  | 'medium'
  | 'large';

export interface EffectSizeSummary {
  name: 'cohen_d' | 'eta_squared' | 'rank_biserial' | 'epsilon_squared';
  value: number;
  magnitude: EffectSizeMagnitude;
}

export interface GroupStatsSummary {
  name: string;
  n: number;
  mean: number;
  std: number;
  median: number;
  iqr: number;
  min: number;
  max: number;
}

export interface CompareGroupsInput {
  datasetVersionId?: string;
  datasetId?: string;
  valueColumn: string;
  groupColumn: string;
  test?: GroupComparisonTestRequest;
  alpha?: number;
}

export interface CompareGroupsResult {
  valueColumn: string;
  groupColumn: string;
  selectedTest: ExecutedComparisonTest;
  selectionReason: string;
  statisticName: 't' | 'F' | 'U' | 'H';
  statistic: number;
  degreesOfFreedom: number | [number, number] | null;
  pValue: number;
  alpha: number;
  significant: boolean;
  effectSize: EffectSizeSummary;
  groups: GroupStatsSummary[];
}

export type CorrelationMethodRequest = 'auto' | 'pearson' | 'spearman';

export interface CorrelateInput {
  datasetVersionId?: string;
  datasetId?: string;
  xColumn?: string;
  yColumn?: string;
  columns?: string[];
  method?: CorrelationMethodRequest;
  alpha?: number;
}

export interface CorrelationPairItem {
  xColumn: string;
  yColumn: string;
  n: number;
  pearsonR: number;
  pearsonPValue: number;
  ci95Low: number | null;
  ci95High: number | null;
  rSquared: number;
  spearmanRho: number;
  spearmanPValue: number;
  primaryMethod: 'pearson' | 'spearman';
  primaryCoefficient: number;
  primaryPValue: number;
  fdrQValue?: number | null;
  significant: boolean;
  strength: EffectSizeMagnitude;
}

export interface CorrelateResult {
  mode: 'pair' | 'matrix';
  methodUsed: 'pearson' | 'spearman';
  alpha: number;
  columnsEvaluated: string[];
  pairs: CorrelationPairItem[];
}

export type AnomalyMethodRequest =
  | 'auto'
  | 'mad_zscore'
  | 'iqr'
  | 'rolling_zscore';

export type ExecutedAnomalyMethod = 'mad_zscore' | 'iqr' | 'rolling_zscore';

export interface DetectAnomalyInput {
  datasetVersionId?: string;
  datasetId?: string;
  valueColumn: string;
  timeColumn?: string | null;
  labelColumns?: string[];
  method?: AnomalyMethodRequest;
  sensitivity?: number;
  maxAnomalies?: number;
}

export interface AnomalyRecordItem {
  rowIndex: number;
  value: number;
  score: number;
  direction: 'high' | 'low';
  timestamp?: string | null;
  context?: Record<string, string | number | boolean | null>;
}

export interface DetectAnomalyResult {
  valueColumn: string;
  timeColumn?: string | null;
  selectedMethod: ExecutedAnomalyMethod;
  selectionReason: string;
  threshold: number;
  bounds: {
    lower: number | null;
    upper: number | null;
  };
  baselineCenter: number;
  baselineScale: number;
  totalEvaluated: number;
  anomalyCount: number;
  anomalyRatio: number;
  anomalies: AnomalyRecordItem[];
}

export interface DescribeStatsInput {
  datasetVersionId?: string;
  datasetId?: string;
  columns?: string[];
}

export interface ColumnDescriptiveDetail {
  name: string;
  type: ColumnSemanticType;
  subType?: ColumnSubType | null;
  nValid: number;
  missingCount: number;
  missingRatio: number;
  uniqueCount: number;
  numeric?: {
    mean: number;
    std: number;
    se: number;
    ci95Low: number;
    ci95High: number;
    min: number;
    p05: number;
    p25: number;
    median: number;
    p75: number;
    p95: number;
    max: number;
    iqr: number;
    cv: number | null;
    skew: number;
    kurtosis: number;
  } | null;
  categorical?: {
    topValues: Array<{ value: string; count: number; ratio: number }>;
    entropy: number;
    dominanceRatio: number;
  } | null;
}

export interface DescribeStatsResult {
  rowsTotal: number;
  columns: ColumnDescriptiveDetail[];
}

export interface CleaningSuggestionItem {
  step: CleaningStep;
  priority: 'high' | 'medium' | 'low';
  reason: string;
  estimatedImpact: string;
}

export interface SuggestCleaningResult {
  totalSuggestions: number;
  suggestions: CleaningSuggestionItem[];
}

// ============================================================================
// Unified Tool Layer, API Keys & Audit Contracts
// ============================================================================

export type ToolCategory =
  | 'discovery'
  | 'ingest'
  | 'profiling'
  | 'cleaning'
  | 'visualization'
  | 'statistics'
  | 'domain';

export type ToolExecutionMode = 'sync' | 'async';

export type ToolResponseMode = 'full' | 'compact';

export type ToolExportFormat = 'raw' | 'openai' | 'mcp';

export type ApiKeyScope = 'tools:read' | 'tools:write';

export type ToolCallerType = 'ui_jwt' | 'b2b_api_key' | 'mcp_agent';

export interface ToolDescriptor {
  name: string;
  category: ToolCategory;
  title: string;
  description: string;
  mutatesData: boolean;
  executionMode: ToolExecutionMode;
  requiredScope: ApiKeyScope;
  inputSchema: Record<string, unknown>;
  outputSchema: Record<string, unknown>;
}

export interface ToolProvenance {
  tool: string;
  datasetId?: string | null;
  datasetVersionId?: string | null;
  params: Record<string, unknown>;
  rowsTotal?: number | null;
  rowsUsed?: number | null;
  method?: string | null;
  executedAt: string;
  durationMs: number;
}

export interface CompactChartSummary {
  type: ChartType;
  title: string;
  subtitle?: string | null;
  columns: ChartColumnInfo[];
  stats: unknown;
  meta: ChartMeta;
  hints?: ChartHints;
}

export interface ToolInvokeResponse<TResult = unknown> {
  ok: boolean;
  executionMode: ToolExecutionMode;
  jobId?: string | null;
  summary: string;
  result: TResult;
  chart?: ChartPayload | null;
  chartCompact?: CompactChartSummary | null;
  provenance: ToolProvenance;
  caveats: string[];
}

export interface ApiKeyItem {
  id: string;
  workspaceId: string;
  name: string;
  keyPrefix: string;
  scopes: ApiKeyScope[];
  rateLimitPerMin: number;
  lastUsedAt: string | null;
  expiresAt: string | null;
  revokedAt: string | null;
  createdAt: string;
}

export interface CreateApiKeyResponse {
  apiKey: ApiKeyItem;
  rawKey: string;
}

export interface ToolAuditLogItem {
  id: string;
  toolName: string;
  callerType: ToolCallerType;
  apiKeyPrefix?: string | null;
  datasetVersionId?: string | null;
  status: 'ok' | 'error';
  durationMs: number;
  errorMessage?: string | null;
  createdAt: string;
}
