"use client";

import type {
  ChartKindRequest,
  ChartPayload,
  ColumnSemanticType,
  ColumnSubType,
  DatasetKind,
} from "@pipeverse/contracts";
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  ChevronLeft,
  ChevronRight,
  Layers,
  Loader2,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { BusinessAnalystPanel } from "@/features/business/BusinessAnalystPanel";
import { ChartRenderer } from "@/features/charts/ChartRenderer";
import { Sparkline } from "@/features/charts/charts/Sparkline";
import { QualityCleaningPanel } from "@/features/cleaning/QualityCleaningPanel";
import {
  api,
  type DatasetColumnItem,
  type DatasetOverviewResponse,
  type DatasetPreviewResponse,
} from "@/lib/api";

const COLUMN_TYPES: ColumnSemanticType[] = [
  "numeric",
  "categorical",
  "ordinal",
  "datetime",
  "text",
  "geo",
  "id",
  "boolean",
];

const SUBTYPES_BY_TYPE: Record<ColumnSemanticType, ColumnSubType[]> = {
  numeric: ["integer", "float", "currency", "percentage", "duration"],
  categorical: ["nominal"],
  ordinal: ["likert", "level"],
  boolean: ["binary"],
  datetime: ["date", "time", "datetime"],
  text: ["free_text"],
  geo: ["coordinate", "admin_area"],
  id: ["identifier"],
};

const DATASET_KIND_LABELS: Record<DatasetKind, string> = {
  tabular: "Bảng thông thường (Tabular)",
  timeseries: "Chuỗi thời gian (Time Series)",
  tabular_timeseries: "Chuỗi thời gian (Time Series)",
  survey: "Khảo sát (Survey)",
  event_log: "Log sự kiện / Giao dịch (Event Log)",
  text: "Văn bản (Text Corpus)",
  geo: "Địa lý (Geo Dataset)",
};

const CHART_KIND_OPTIONS: Array<{ value: ChartKindRequest; label: string }> = [
  { value: "auto", label: "Tự động gợi ý (Auto)" },
  { value: "histogram", label: "Histogram (Freedman–Diaconis)" },
  { value: "boxplot", label: "BoxPlot (IQR & Ngoại lệ)" },
  { value: "bar", label: "Bar Chart (Top-N + Khác)" },
  { value: "donut", label: "Donut Chart (Tỷ trọng vòng)" },
  { value: "treemap", label: "Treemap (Phân cấp d3-hierarchy)" },
  { value: "timeseries", label: "Time Series (Resample + Brush Zoom)" },
  { value: "scatter", label: "Scatter Plot (Delaunay + Hồi quy)" },
  { value: "heatmap", label: "Heatmap (Tương quan / Bảng chéo)" },
  { value: "likert", label: "Likert Diverging Bar (Thang thứ tự)" },
  { value: "qqplot", label: "QQ-Plot (Kiểm tra chuẩn tắc)" },
  { value: "missing_matrix", label: "Missing Matrix (Canvas dữ liệu thiếu)" },
];

type VisualPresetMode = "columns" | "correlation" | "missing_matrix" | "likert_all";

const NONE_EXTRA_COL = "__none__";

function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function summarizeColumnStats(col: DatasetColumnItem): string {
  const s = col.stats;
  if (!s) return "—";
  if (s.stats && typeof s.stats.mean === "number") {
    return `min ${s.min ?? "—"} • p50 ${s.stats.p50 ?? "—"} • mean ${s.stats.mean} • max ${s.max ?? "—"}`;
  }
  if (s.top && s.top.length > 0) {
    return s.top
      .slice(0, 3)
      .map(([v, c]) => `${v} (${c})`)
      .join(", ");
  }
  if (s.min !== undefined && s.max !== undefined && s.min !== null) {
    return `${s.min} → ${s.max}`;
  }
  return "—";
}

export function DatasetView({ datasetId }: { datasetId: string }) {
  const [activeTab, setActiveTab] = useState<string>("overview");
  const [data, setData] = useState<DatasetOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [preview, setPreview] = useState<DatasetPreviewResponse | null>(null);
  const [previewPage, setPreviewPage] = useState(1);
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [updatingCol, setUpdatingCol] = useState<string | null>(null);

  // D3 Visual Explorer state
  const [presetMode, setPresetMode] = useState<VisualPresetMode>("columns");
  const [primaryCol, setPrimaryCol] = useState<string>("");
  const [secondaryCol, setSecondaryCol] = useState<string>(NONE_EXTRA_COL);
  const [tertiaryCol, setTertiaryCol] = useState<string>(NONE_EXTRA_COL);
  const [chartKind, setChartKind] = useState<ChartKindRequest>("auto");
  const [chartPayload, setChartPayload] = useState<ChartPayload | null>(null);
  const [loadingChart, setLoadingChart] = useState(false);
  const [chartError, setChartError] = useState<string | null>(null);

  const chartReqSeq = useRef(0);

  const loadOverview = useCallback(async () => {
    try {
      setError(null);
      const res = await api.getDatasetOverview(datasetId);
      setData(res);
      const colNames = new Set(res.columns.map((c) => c.name));
      if (res.columns.length > 0) {
        const firstNonId = res.columns.find((c) => c.effectiveType !== "id");
        const fallbackCol = (firstNonId ?? res.columns[0]).name;
        setPrimaryCol((prev) => (prev && colNames.has(prev) ? prev : fallbackCol));
        setSecondaryCol((prev) =>
          prev !== NONE_EXTRA_COL && colNames.has(prev) ? prev : NONE_EXTRA_COL,
        );
        setTertiaryCol((prev) =>
          prev !== NONE_EXTRA_COL && colNames.has(prev) ? prev : NONE_EXTRA_COL,
        );
      } else {
        setPrimaryCol("");
        setSecondaryCol(NONE_EXTRA_COL);
        setTertiaryCol(NONE_EXTRA_COL);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không tải được dataset");
    } finally {
      setLoading(false);
    }
  }, [datasetId]);

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) void loadOverview();
    });
    return () => {
      active = false;
    };
  }, [loadOverview]);

  useEffect(() => {
    if (data?.dataset.status !== "READY") return;
    let active = true;
    Promise.resolve().then(() => {
      if (!active) return;
      setLoadingPreview(true);
      api
        .getDatasetPreview(datasetId, previewPage, 20)
        .then((res) => {
          if (active) setPreview(res);
        })
        .catch(() => {})
        .finally(() => {
          if (active) setLoadingPreview(false);
        });
    });
    return () => {
      active = false;
    };
  }, [datasetId, data?.dataset.status, data?.version?.id, previewPage]);

  const fetchChart = useCallback(
    async (
      mode: VisualPresetMode,
      col1: string,
      col2: string,
      col3: string,
      kind: ChartKindRequest,
    ) => {
      if (data?.dataset.status !== "READY") return;
      if (mode === "columns" && !col1 && kind !== "missing_matrix") return;

      const seq = ++chartReqSeq.current;
      setLoadingChart(true);
      setChartError(null);
      try {
        let reqKind: ChartKindRequest = kind;
        let cols: string[] = [];

        if (mode === "correlation") {
          reqKind = "heatmap";
          cols = [];
        } else if (mode === "missing_matrix") {
          reqKind = "missing_matrix";
          cols = [];
        } else if (mode === "likert_all") {
          reqKind = "likert";
          cols = [];
        } else if (kind === "missing_matrix") {
          cols = [];
        } else {
          const picked = [col1];
          if (col2 && col2 !== NONE_EXTRA_COL && !picked.includes(col2)) {
            picked.push(col2);
          }
          if (col3 && col3 !== NONE_EXTRA_COL && !picked.includes(col3)) {
            picked.push(col3);
          }
          cols = picked;
        }

        const res = await api.createChart(datasetId, {
          kind: reqKind,
          columns: cols,
        });
        if (seq === chartReqSeq.current) {
          setChartPayload(res);
        }
      } catch (err) {
        if (seq === chartReqSeq.current) {
          setChartError(
            err instanceof Error ? err.message : "Không thể dựng biểu đồ",
          );
        }
      } finally {
        if (seq === chartReqSeq.current) {
          setLoadingChart(false);
        }
      }
    },
    [datasetId, data?.dataset.status],
  );

  useEffect(() => {
    if (activeTab !== "visualize") return;
    let active = true;
    Promise.resolve().then(() => {
      if (active) {
        void fetchChart(presetMode, primaryCol, secondaryCol, tertiaryCol, chartKind);
      }
    });
    return () => {
      active = false;
    };
  }, [
    activeTab,
    presetMode,
    primaryCol,
    secondaryCol,
    tertiaryCol,
    chartKind,
    data?.version?.id,
    fetchChart,
  ]);

  async function handleTypeChange(
    colName: string,
    userType: ColumnSemanticType,
  ) {
    setUpdatingCol(colName);
    try {
      const defaultSub = SUBTYPES_BY_TYPE[userType][0];
      await api.updateColumnType(datasetId, colName, {
        userType,
        userSubType: defaultSub,
      });
      await loadOverview();
    } finally {
      setUpdatingCol(null);
    }
  }

  async function handleSubTypeChange(
    colName: string,
    userSubType: ColumnSubType,
  ) {
    setUpdatingCol(colName);
    try {
      await api.updateColumnType(datasetId, colName, { userSubType });
      await loadOverview();
    } finally {
      setUpdatingCol(null);
    }
  }

  function handleQuickVisualizeColumn(colName: string) {
    setPresetMode("columns");
    setPrimaryCol(colName);
    setSecondaryCol(NONE_EXTRA_COL);
    setTertiaryCol(NONE_EXTRA_COL);
    setChartKind("auto");
    setActiveTab("visualize");
  }

  function handleChartKindChange(nextKind: ChartKindRequest) {
    setChartKind(nextKind);
    if (!data) return;
    // Auto-pick a sensible 2nd column if user picks scatter or crosstab heatmap with only 1 col selected
    if (
      (nextKind === "scatter" || nextKind === "heatmap") &&
      secondaryCol === NONE_EXTRA_COL
    ) {
      const candidate =
        nextKind === "scatter"
          ? data.columns.find(
              (c) => c.name !== primaryCol && c.effectiveType === "numeric",
            )
          : data.columns.find(
              (c) => c.name !== primaryCol && c.effectiveType !== "id",
            );
      if (candidate) {
        setSecondaryCol(candidate.name);
      }
    }
  }

  async function handleVersionChanged() {
    setPreviewPage(1);
    setChartPayload(null);
    await loadOverview();
  }

  const profile = data?.profile;
  const actionableWarningCount =
    profile?.warnings.filter((w) => w.code !== "suspected_id").length ?? 0;

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-8">
      <div className="space-y-2">
        <Link
          href="/"
          className={buttonVariants({
            variant: "ghost",
            size: "xs",
            className: "-ml-2 text-muted-foreground",
          })}
        >
          <ArrowLeft className="size-3.5" />
          Quay lại danh sách Datasets
        </Link>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight">
              {data?.dataset.name ?? "Đang tải Dataset..."}
            </h1>
            {data && (
              <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <Badge
                  variant="outline"
                  className="border-emerald-500/40 bg-emerald-500/10 text-emerald-400"
                >
                  {data.dataset.status}
                </Badge>
                {profile?.time_range && (
                  <span>
                    Khoảng thời gian ({profile.time_range.column}):{" "}
                    {profile.time_range.min} → {profile.time_range.max}
                  </span>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      <Separator />

      {loading && (
        <p className="text-sm text-muted-foreground">
          Đang tải thông tin tổng quan...
        </p>
      )}

      {error && (
        <Alert variant="destructive">
          <AlertCircle className="size-4" />
          <AlertTitle>Không thể tải dataset</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {data && (
        <Tabs
          value={activeTab}
          onValueChange={(val) => {
            if (val) setActiveTab(val);
          }}
          className="space-y-6"
        >
          <TabsList>
            <TabsTrigger value="overview">Tổng quan (UC2)</TabsTrigger>
            <TabsTrigger value="columns">Cột & Kiểu 3 tầng (UC1)</TabsTrigger>
            <TabsTrigger value="quality">
              Chất lượng & Làm sạch (UC4)
              {actionableWarningCount > 0 && (
                <Badge variant="secondary" className="ml-1 px-1.5 py-0 text-[10px]">
                  {actionableWarningCount}
                </Badge>
              )}
            </TabsTrigger>
            <TabsTrigger value="visualize">Trực quan D3.js (UC3)</TabsTrigger>
            <TabsTrigger value="business">Phân tích Kinh doanh</TabsTrigger>
          </TabsList>

          {/* TAB 1: OVERVIEW */}
          <TabsContent value="overview" className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card>
                <CardHeader className="pb-2">
                  <CardDescription>Số dòng</CardDescription>
                  <CardTitle className="text-2xl">
                    {data.version?.rows?.toLocaleString() ?? "—"}
                  </CardTitle>
                </CardHeader>
              </Card>
              <Card>
                <CardHeader className="pb-2">
                  <CardDescription>Số cột</CardDescription>
                  <CardTitle className="text-2xl">
                    {data.version?.cols ?? "—"}
                  </CardTitle>
                </CardHeader>
              </Card>
              <Card>
                <CardHeader className="pb-2">
                  <CardDescription>Dung lượng file gốc</CardDescription>
                  <CardTitle className="text-2xl">
                    {formatBytes(data.version?.sizeBytes)}
                  </CardTitle>
                </CardHeader>
              </Card>
              <Card>
                <CardHeader className="pb-2">
                  <CardDescription>Loại bộ dữ liệu (Tầng 3)</CardDescription>
                  <CardTitle className="text-base">
                    {profile?.dataset_kind
                      ? DATASET_KIND_LABELS[profile.dataset_kind] ??
                        profile.dataset_kind
                      : "—"}
                  </CardTitle>
                </CardHeader>
              </Card>
            </div>

            <div className="grid gap-4 lg:grid-cols-3">
              <Card className="lg:col-span-2">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <AlertTriangle className="size-4 text-amber-400" />
                    Cảnh báo chất lượng tự động ({profile?.warnings.length ?? 0})
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  {profile && profile.warnings.length > 0 ? (
                    <div className="space-y-2">
                      {profile.warnings.map((w, idx) => (
                        <Alert key={`${w.code}-${w.column ?? idx}`}>
                          <AlertTriangle className="size-4 text-amber-400" />
                          <AlertTitle className="text-xs uppercase">
                            {w.code}
                            {w.column ? ` (${w.column})` : ""}
                          </AlertTitle>
                          <AlertDescription className="text-xs">
                            {w.message}
                          </AlertDescription>
                        </Alert>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-muted-foreground">
                      Không phát hiện cảnh báo chất lượng.
                    </p>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <Sparkles className="size-4" />
                    Domain Pack gợi ý
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  {profile && profile.suggested_packs.length > 0 ? (
                    <div className="space-y-2">
                      {profile.suggested_packs.map((p) => (
                        <div
                          key={p.pack}
                          className="flex items-center justify-between rounded-lg border border-border bg-muted/30 px-3 py-2 text-xs"
                        >
                          <span className="font-medium capitalize">
                            {p.pack}
                          </span>
                          <Badge variant="secondary">
                            {Math.round(p.score * 100)}% phù hợp
                          </Badge>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-muted-foreground">
                      Chưa có gợi ý cụ thể.
                    </p>
                  )}
                </CardContent>
              </Card>
            </div>

            <Card>
              <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <Layers className="size-4" />
                  Xem trước dữ liệu (DuckDB đọc trực tiếp Parquet)
                </CardTitle>
                {preview && (
                  <div className="flex items-center gap-2 text-xs text-muted-foreground">
                    <span>
                      Trang {preview.page} /{" "}
                      {Math.max(1, Math.ceil(preview.total_rows / preview.limit))}
                    </span>
                    <Button
                      variant="outline"
                      size="icon-xs"
                      disabled={previewPage <= 1}
                      onClick={() => setPreviewPage((p) => Math.max(1, p - 1))}
                    >
                      <ChevronLeft className="size-3.5" />
                    </Button>
                    <Button
                      variant="outline"
                      size="icon-xs"
                      disabled={previewPage * preview.limit >= preview.total_rows}
                      onClick={() => setPreviewPage((p) => p + 1)}
                    >
                      <ChevronRight className="size-3.5" />
                    </Button>
                  </div>
                )}
              </CardHeader>
              <CardContent>
                {loadingPreview ? (
                  <p className="text-xs text-muted-foreground">
                    Đang truy vấn Parquet...
                  </p>
                ) : preview ? (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        {preview.columns.map((col) => (
                          <TableHead key={col} className="whitespace-nowrap">
                            {col}
                          </TableHead>
                        ))}
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {preview.rows.map((row, idx) => (
                        <TableRow key={idx}>
                          {preview.columns.map((col) => (
                            <TableCell
                              key={col}
                              className="max-w-[220px] truncate whitespace-nowrap text-xs"
                            >
                              {row[col] === null || row[col] === undefined ? (
                                <span className="italic text-muted-foreground">
                                  null
                                </span>
                              ) : (
                                String(row[col])
                              )}
                            </TableCell>
                          ))}
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                ) : null}
              </CardContent>
            </Card>
          </TabsContent>

          {/* TAB 2: COLUMNS, SPARKLINES & TYPE OVERRIDE */}
          <TabsContent value="columns">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">
                  Phân loại kiểu cột & Sparkline (UC1)
                </CardTitle>
                <CardDescription>
                  Sparkline được vẽ trực tiếp bằng D3 từ `profile.json` (không gọi
                  thêm API). Bấm &ldquo;Vẽ D3&rdquo; để mở chi tiết ở tab Trực quan.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Tên cột</TableHead>
                      <TableHead>Phân phối nhanh</TableHead>
                      <TableHead>Kiểu chính (8 loại)</TableHead>
                      <TableHead>Kiểu con (Sub-type)</TableHead>
                      <TableHead>Thiếu</TableHead>
                      <TableHead>Duy nhất</TableHead>
                      <TableHead>Tóm tắt</TableHead>
                      <TableHead className="text-right">Trực quan</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {data.columns.map((col) => {
                      const subChoices = SUBTYPES_BY_TYPE[col.effectiveType] ?? [];
                      return (
                        <TableRow key={col.id}>
                          <TableCell className="font-medium">
                            <div>{col.name}</div>
                            {col.unit && (
                              <span className="text-[10px] text-muted-foreground">
                                Đơn vị: {col.unit}
                              </span>
                            )}
                          </TableCell>
                          <TableCell>
                            <Sparkline
                              sparkline={col.stats?.sparkline}
                              semanticType={col.effectiveType}
                            />
                          </TableCell>
                          <TableCell>
                            <Select
                              value={col.effectiveType}
                              disabled={updatingCol === col.name}
                              onValueChange={(val) => {
                                if (val) {
                                  handleTypeChange(
                                    col.name,
                                    val as ColumnSemanticType,
                                  );
                                }
                              }}
                            >
                              <SelectTrigger size="sm" className="w-32">
                                <SelectValue />
                              </SelectTrigger>
                              <SelectContent>
                                {COLUMN_TYPES.map((t) => (
                                  <SelectItem key={t} value={t}>
                                    {t}
                                  </SelectItem>
                                ))}
                              </SelectContent>
                            </Select>
                          </TableCell>
                          <TableCell>
                            {subChoices.length > 1 ? (
                              <Select
                                value={col.effectiveSubType ?? subChoices[0]}
                                disabled={updatingCol === col.name}
                                onValueChange={(val) => {
                                  if (val) {
                                    handleSubTypeChange(
                                      col.name,
                                      val as ColumnSubType,
                                    );
                                  }
                                }}
                              >
                                <SelectTrigger size="sm" className="w-32">
                                  <SelectValue />
                                </SelectTrigger>
                                <SelectContent>
                                  {subChoices.map((st) => (
                                    <SelectItem key={st} value={st}>
                                      {st}
                                    </SelectItem>
                                  ))}
                                </SelectContent>
                              </Select>
                            ) : (
                              <Badge variant="outline">
                                {col.effectiveSubType ?? subChoices[0] ?? "—"}
                              </Badge>
                            )}
                          </TableCell>
                          <TableCell className="text-xs text-muted-foreground">
                            {col.stats
                              ? `${Math.round(col.stats.missing * 1000) / 10}%`
                              : "—"}
                          </TableCell>
                          <TableCell className="text-xs text-muted-foreground">
                            {col.stats?.unique?.toLocaleString() ?? "—"}
                          </TableCell>
                          <TableCell className="max-w-52 truncate text-xs text-muted-foreground">
                            {summarizeColumnStats(col)}
                          </TableCell>
                          <TableCell className="text-right">
                            <Button
                              variant="ghost"
                              size="xs"
                              onClick={() => handleQuickVisualizeColumn(col.name)}
                            >
                              <BarChart3 className="size-3.5" />
                              Vẽ D3
                            </Button>
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          </TabsContent>

          {/* TAB 3: QUALITY & VERSIONED CLEANING (UC4) */}
          <TabsContent value="quality">
            <QualityCleaningPanel
              datasetId={datasetId}
              versionId={data.version?.id}
              columns={data.columns}
              profile={profile ?? null}
              onVersionChanged={handleVersionChanged}
            />
          </TabsContent>

          {/* TAB 4: D3 VISUALIZATION (UC3) */}
          <TabsContent value="visualize" className="space-y-6">
            <Card>
              <CardHeader className="space-y-3">
                <div>
                  <CardTitle className="text-base">
                    Studio Trực quan D3.js — 11 Loại Biểu đồ & Brush Zoom (UC3)
                  </CardTitle>
                  <CardDescription>
                    Python tính toán thống kê & mật độ (Freedman–Diaconis, IQR,
                    OLS, Pearson/Spearman, Hierarchy, Quantiles) • React dựng
                    SVG/Canvas & D3 tính toán toán học.
                  </CardDescription>
                </div>

                {/* Dataset-wide Quick Presets */}
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <Button
                    size="xs"
                    variant={presetMode === "columns" ? "default" : "outline"}
                    onClick={() => setPresetMode("columns")}
                  >
                    Khám phá theo cột (1–3 biến)
                  </Button>
                  <Button
                    size="xs"
                    variant={
                      presetMode === "correlation" ? "default" : "outline"
                    }
                    onClick={() => setPresetMode("correlation")}
                  >
                    Ma trận Tương quan (Heatmap toàn bảng)
                  </Button>
                  <Button
                    size="xs"
                    variant={
                      presetMode === "missing_matrix" ? "default" : "outline"
                    }
                    onClick={() => setPresetMode("missing_matrix")}
                  >
                    Bản đồ Dữ liệu Thiếu (Canvas)
                  </Button>
                  <Button
                    size="xs"
                    variant={
                      presetMode === "likert_all" ? "default" : "outline"
                    }
                    onClick={() => setPresetMode("likert_all")}
                  >
                    So sánh Thang đo Likert
                  </Button>
                </div>
              </CardHeader>

              {presetMode === "columns" && (
                <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  <div className="space-y-1.5">
                    <span className="text-xs font-medium text-muted-foreground">
                      Cột 1 (Trục chính / Nhóm cha)
                    </span>
                    <Select
                      value={primaryCol}
                      onValueChange={(v) => {
                        if (v) setPrimaryCol(v);
                      }}
                    >
                      <SelectTrigger className="w-full">
                        <SelectValue placeholder="Chọn cột" />
                      </SelectTrigger>
                      <SelectContent>
                        {data.columns.map((c) => (
                          <SelectItem key={c.id} value={c.name}>
                            {c.name} ({c.effectiveType})
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-1.5">
                    <span className="text-xs font-medium text-muted-foreground">
                      Cột 2 (Trục Y / Nhóm con / Giá trị)
                    </span>
                    <Select
                      value={secondaryCol}
                      onValueChange={(v) => {
                        if (v) setSecondaryCol(v);
                      }}
                    >
                      <SelectTrigger className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value={NONE_EXTRA_COL}>
                          (Không dùng cột 2)
                        </SelectItem>
                        {data.columns
                          .filter((c) => c.name !== primaryCol)
                          .map((c) => (
                            <SelectItem key={c.id} value={c.name}>
                              {c.name} ({c.effectiveType})
                            </SelectItem>
                          ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-1.5">
                    <span className="text-xs font-medium text-muted-foreground">
                      Cột 3 (Màu nhóm / Trọng số — tùy chọn)
                    </span>
                    <Select
                      value={tertiaryCol}
                      onValueChange={(v) => {
                        if (v) setTertiaryCol(v);
                      }}
                    >
                      <SelectTrigger className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value={NONE_EXTRA_COL}>
                          (Không dùng cột 3)
                        </SelectItem>
                        {data.columns
                          .filter(
                            (c) =>
                              c.name !== primaryCol && c.name !== secondaryCol,
                          )
                          .map((c) => (
                            <SelectItem key={c.id} value={c.name}>
                              {c.name} ({c.effectiveType})
                            </SelectItem>
                          ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-1.5">
                    <span className="text-xs font-medium text-muted-foreground">
                      Loại biểu đồ D3 (11 loại)
                    </span>
                    <Select
                      value={chartKind}
                      onValueChange={(v) => {
                        if (v) handleChartKindChange(v as ChartKindRequest);
                      }}
                    >
                      <SelectTrigger className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {CHART_KIND_OPTIONS.map((opt) => (
                          <SelectItem key={opt.value} value={opt.value}>
                            {opt.label}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>
                </CardContent>
              )}
            </Card>

            {loadingChart && (
              <Card>
                <CardContent className="flex h-64 items-center justify-center gap-2 text-sm text-muted-foreground">
                  <Loader2 className="size-4 animate-spin" />
                  Python đang tính toán payload biểu đồ...
                </CardContent>
              </Card>
            )}

            {chartError && !loadingChart && (
              <Alert variant="destructive">
                <AlertCircle className="size-4" />
                <AlertTitle>Không thể vẽ biểu đồ</AlertTitle>
                <AlertDescription>{chartError}</AlertDescription>
              </Alert>
            )}

            {chartPayload && !loadingChart && !chartError && (
              <ChartRenderer payload={chartPayload} />
            )}
          </TabsContent>

          {/* TAB 5: BUSINESS ANALYST (UC5 / UC7) */}
          <TabsContent value="business">
            <BusinessAnalystPanel
              datasetId={datasetId}
              versionId={data.version?.id}
              columns={data.columns}
            />
          </TabsContent>
        </Tabs>
      )}
    </main>
  );
}
