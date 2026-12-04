"use client";

import type {
  AnomalyMethodRequest,
  CompareGroupsResult,
  CorrelateResult,
  CorrelationMethodRequest,
  DetectAnomalyResult,
  GroupComparisonTestRequest,
  ToolInvokeResponse,
  ToolProvenance,
} from "@pipeverse/contracts";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  FlaskConical,
  GitCompareArrows,
  Loader2,
  Radar,
  ShieldCheck,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ChartRenderer } from "@/features/charts/ChartRenderer";
import { api, type DatasetColumnItem } from "@/lib/api";

function ProvenanceAndCaveats({
  provenance,
  caveats,
}: {
  provenance: ToolProvenance;
  caveats: string[];
}) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border/70 bg-muted/25 px-3 py-2 text-[11px] text-muted-foreground">
        <span className="inline-flex items-center gap-1 font-medium text-foreground">
          <ShieldCheck className="size-3.5 text-emerald-400" />
          Provenance tái lập:
        </span>
        <code className="rounded bg-background px-1.5 py-0.5 font-mono text-[10px]">
          tool={provenance.tool}
        </code>
        {provenance.datasetVersionId && (
          <code className="rounded bg-background px-1.5 py-0.5 font-mono text-[10px]">
            version={provenance.datasetVersionId}
          </code>
        )}
        {provenance.method && (
          <code className="rounded bg-background px-1.5 py-0.5 font-mono text-[10px]">
            method={provenance.method}
          </code>
        )}
        {provenance.rowsUsed !== null && provenance.rowsUsed !== undefined && (
          <span>
            Dòng sử dụng: {provenance.rowsUsed.toLocaleString()}
            {provenance.rowsTotal
              ? ` / ${provenance.rowsTotal.toLocaleString()}`
              : ""}
          </span>
        )}
        <span>• {provenance.durationMs} ms</span>
      </div>

      {caveats.length > 0 && (
        <Alert>
          <AlertTriangle className="size-4 text-amber-400" />
          <AlertTitle className="text-xs font-semibold">
            Lưu ý phương pháp luận & Giả định ({caveats.length})
          </AlertTitle>
          <AlertDescription>
            <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-muted-foreground">
              {caveats.map((c, idx) => (
                <li key={idx}>{c}</li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      )}
    </div>
  );
}

export function StatisticalLabPanel({
  datasetId,
  versionId,
  columns,
}: {
  datasetId: string;
  versionId?: string | null;
  columns: DatasetColumnItem[];
}) {
  const numericCols = useMemo(
    () =>
      columns
        .filter((c) => c.effectiveType === "numeric")
        .map((c) => c.name),
    [columns],
  );
  const groupCols = useMemo(
    () =>
      columns
        .filter((c) =>
          ["categorical", "ordinal", "boolean", "geo"].includes(c.effectiveType),
        )
        .map((c) => c.name),
    [columns],
  );
  const corrCandidateCols = useMemo(
    () =>
      columns
        .filter((c) => ["numeric", "ordinal"].includes(c.effectiveType))
        .map((c) => c.name),
    [columns],
  );
  const timeCols = useMemo(
    () =>
      columns
        .filter((c) => c.effectiveType === "datetime")
        .map((c) => c.name),
    [columns],
  );

  // 1. Compare Groups state
  const [cgValueCol, setCgValueCol] = useState<string>("");
  const [cgGroupCol, setCgGroupCol] = useState<string>("");
  const [cgTest, setCgTest] = useState<GroupComparisonTestRequest>("auto");
  const [cgLoading, setCgLoading] = useState(false);
  const [cgError, setCgError] = useState<string | null>(null);
  const [cgResponse, setCgResponse] =
    useState<ToolInvokeResponse<CompareGroupsResult> | null>(null);

  const effCgValue =
    cgValueCol && numericCols.includes(cgValueCol)
      ? cgValueCol
      : (numericCols[0] ?? "");
  const effCgGroup =
    cgGroupCol && groupCols.includes(cgGroupCol)
      ? cgGroupCol
      : (groupCols[0] ?? "");

  // 2. Correlate state
  const [corrMode, setCorrMode] = useState<"matrix" | "pair">("matrix");
  const [corrMethod, setCorrMethod] = useState<CorrelationMethodRequest>("auto");
  const [corrX, setCorrX] = useState<string>("");
  const [corrY, setCorrY] = useState<string>("");
  const [corrLoading, setCorrLoading] = useState(false);
  const [corrError, setCorrError] = useState<string | null>(null);
  const [corrResponse, setCorrResponse] =
    useState<ToolInvokeResponse<CorrelateResult> | null>(null);

  const effCorrX =
    corrX && corrCandidateCols.includes(corrX)
      ? corrX
      : (corrCandidateCols[0] ?? "");
  const effCorrY =
    corrY && corrCandidateCols.includes(corrY) && corrY !== effCorrX
      ? corrY
      : (corrCandidateCols.find((c) => c !== effCorrX) ??
        corrCandidateCols[0] ??
        "");

  // 3. Detect Anomaly state
  const [anomValueCol, setAnomValueCol] = useState<string>("");
  const [anomTimeCol, setAnomTimeCol] = useState<string>("__none__");
  const [anomMethod, setAnomMethod] = useState<AnomalyMethodRequest>("auto");
  const [anomLoading, setAnomLoading] = useState(false);
  const [anomError, setAnomError] = useState<string | null>(null);
  const [anomResponse, setAnomResponse] =
    useState<ToolInvokeResponse<DetectAnomalyResult> | null>(null);

  const effAnomValue =
    anomValueCol && numericCols.includes(anomValueCol)
      ? anomValueCol
      : (numericCols[0] ?? "");
  const effAnomTime =
    anomTimeCol !== "__none__" && timeCols.includes(anomTimeCol)
      ? anomTimeCol
      : anomTimeCol === "__none__" && timeCols[0]
        ? timeCols[0]
        : "__none__";

  const versionSelector = versionId
    ? { datasetVersionId: versionId }
    : { datasetId };

  async function handleRunCompareGroups() {
    if (!effCgValue || !effCgGroup) return;
    setCgLoading(true);
    setCgError(null);
    try {
      const res = await api.invokeTool<CompareGroupsResult>("compare_groups", {
        ...versionSelector,
        valueColumn: effCgValue,
        groupColumn: effCgGroup,
        test: cgTest,
        alpha: 0.05,
      });
      setCgResponse(res);
    } catch (err) {
      setCgError(err instanceof Error ? err.message : "Kiểm định thất bại");
    } finally {
      setCgLoading(false);
    }
  }

  async function handleRunCorrelate() {
    setCorrLoading(true);
    setCorrError(null);
    try {
      const payload: Record<string, unknown> = {
        ...versionSelector,
        method: corrMethod,
        alpha: 0.05,
      };
      if (corrMode === "pair") {
        payload.xColumn = effCorrX;
        payload.yColumn = effCorrY;
      }
      const res = await api.invokeTool<CorrelateResult>("correlate", payload);
      setCorrResponse(res);
    } catch (err) {
      setCorrError(
        err instanceof Error ? err.message : "Phân tích tương quan thất bại",
      );
    } finally {
      setCorrLoading(false);
    }
  }

  async function handleRunAnomaly() {
    if (!effAnomValue) return;
    setAnomLoading(true);
    setAnomError(null);
    try {
      const res = await api.invokeTool<DetectAnomalyResult>("detect_anomaly", {
        ...versionSelector,
        valueColumn: effAnomValue,
        ...(effAnomTime !== "__none__" ? { timeColumn: effAnomTime } : {}),
        method: anomMethod,
      });
      setAnomResponse(res);
    } catch (err) {
      setAnomError(
        err instanceof Error ? err.message : "Phát hiện bất thường thất bại",
      );
    } finally {
      setAnomLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="pb-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <FlaskConical className="size-4 text-primary" />
                Phòng Thí nghiệm Thống kê & Bất thường (Unified Tool Layer)
              </CardTitle>
              <CardDescription className="mt-1">
                Mọi phép tính dưới đây gọi trực tiếp chuẩn{" "}
                <code className="rounded bg-muted px-1 py-0.5 font-mono text-[11px]">
                  POST /v1/tools/:name/invoke
                </code>{" "}
                ghim cứng phiên bản dữ liệu{" "}
                {versionId ? (
                  <code className="rounded bg-muted px-1 py-0.5 font-mono text-[11px]">
                    {versionId}
                  </code>
                ) : null}{" "}
                — dùng chung 100% với REST B2B và MCP Agent.
              </CardDescription>
            </div>
          </div>
        </CardHeader>
      </Card>

      <Tabs defaultValue="compare" className="space-y-4">
        <TabsList className="h-auto flex-wrap gap-1">
          <TabsTrigger value="compare">
            <GitCompareArrows className="size-3.5" />
            So sánh nhóm (compare_groups)
          </TabsTrigger>
          <TabsTrigger value="correlate">
            <Activity className="size-3.5" />
            Tương quan & FDR (correlate)
          </TabsTrigger>
          <TabsTrigger value="anomaly">
            <Radar className="size-3.5" />
            Bất thường (detect_anomaly)
          </TabsTrigger>
        </TabsList>

        {/* SUBTAB 1: COMPARE GROUPS */}
        <TabsContent value="compare" className="space-y-4">
          <Card>
            <CardContent className="pt-6">
              {numericCols.length === 0 || groupCols.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  Cần ít nhất 1 cột định lượng (numeric) và 1 cột phân nhóm
                  (categorical/ordinal/boolean/geo) để chạy kiểm định so sánh nhóm.
                </p>
              ) : (
                <div className="grid gap-4 sm:grid-cols-4">
                  <div className="space-y-1.5">
                    <Label className="text-xs">Biến định lượng (Value)</Label>
                    <Select
                      value={effCgValue}
                      onValueChange={(v) => {
                        if (v) setCgValueCol(v);
                      }}
                    >
                      <SelectTrigger size="sm" className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {numericCols.map((c) => (
                          <SelectItem key={c} value={c}>
                            {c}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-1.5">
                    <Label className="text-xs">Biến chia nhóm (Group)</Label>
                    <Select
                      value={effCgGroup}
                      onValueChange={(v) => {
                        if (v) setCgGroupCol(v);
                      }}
                    >
                      <SelectTrigger size="sm" className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {groupCols.map((c) => (
                          <SelectItem key={c} value={c}>
                            {c}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-1.5">
                    <Label className="text-xs">Phương pháp kiểm định</Label>
                    <Select
                      value={cgTest}
                      onValueChange={(v) => {
                        if (v) setCgTest(v as GroupComparisonTestRequest);
                      }}
                    >
                      <SelectTrigger size="sm" className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="auto">
                          Tự động chọn (Auto Normality)
                        </SelectItem>
                        <SelectItem value="ttest">
                          Welch&apos;s t-test (2 nhóm)
                        </SelectItem>
                        <SelectItem value="mannwhitney">
                          Mann-Whitney U (2 nhóm)
                        </SelectItem>
                        <SelectItem value="anova">
                          One-way ANOVA (≥2 nhóm)
                        </SelectItem>
                        <SelectItem value="kruskal">
                          Kruskal-Wallis H (≥2 nhóm)
                        </SelectItem>
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="flex items-end">
                    <Button
                      type="button"
                      className="w-full"
                      disabled={cgLoading}
                      onClick={() => void handleRunCompareGroups()}
                    >
                      {cgLoading ? (
                        <>
                          <Loader2 className="size-4 animate-spin" />
                          Đang kiểm định...
                        </>
                      ) : (
                        "Chạy Kiểm định"
                      )}
                    </Button>
                  </div>
                </div>
              )}

              {cgError && (
                <Alert variant="destructive" className="mt-4">
                  <AlertDescription className="text-xs">
                    {cgError}
                  </AlertDescription>
                </Alert>
              )}
            </CardContent>
          </Card>

          {cgResponse && (
            <div className="space-y-4">
              <Card>
                <CardHeader className="pb-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle className="flex items-center gap-2 text-sm">
                      <CheckCircle2 className="size-4 text-emerald-400" />
                      Kết luận Kiểm định
                    </CardTitle>
                    <div className="flex flex-wrap gap-1.5">
                      <Badge
                        variant={
                          cgResponse.result.significant
                            ? "default"
                            : "secondary"
                        }
                      >
                        {cgResponse.result.significant
                          ? `Có ý nghĩa thống kê (p = ${cgResponse.result.pValue})`
                          : `Chưa có ý nghĩa (p = ${cgResponse.result.pValue})`}
                      </Badge>
                      <Badge variant="outline" className="font-mono text-xs">
                        {cgResponse.result.statisticName} ={" "}
                        {cgResponse.result.statistic}
                      </Badge>
                      <Badge variant="outline" className="font-mono text-xs">
                        {cgResponse.result.effectSize.name} ={" "}
                        {cgResponse.result.effectSize.value} (
                        {cgResponse.result.effectSize.magnitude})
                      </Badge>
                    </div>
                  </div>
                  <CardDescription className="pt-1 text-xs text-foreground/90">
                    {cgResponse.summary}
                  </CardDescription>
                  <p className="text-[11px] text-muted-foreground">
                    Lý do chọn phép thử: {cgResponse.result.selectionReason}
                  </p>
                </CardHeader>
                <CardContent className="space-y-4">
                  <ProvenanceAndCaveats
                    provenance={cgResponse.provenance}
                    caveats={cgResponse.caveats}
                  />

                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Nhóm ({cgResponse.result.groupColumn})</TableHead>
                        <TableHead>Cỡ mẫu (n)</TableHead>
                        <TableHead>Trung bình (Mean)</TableHead>
                        <TableHead>Độ lệch chuẩn (SD)</TableHead>
                        <TableHead>Trung vị (Median)</TableHead>
                        <TableHead>IQR</TableHead>
                        <TableHead>Min → Max</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {cgResponse.result.groups.map((g) => (
                        <TableRow key={g.name}>
                          <TableCell className="font-medium">{g.name}</TableCell>
                          <TableCell>{g.n.toLocaleString()}</TableCell>
                          <TableCell className="font-mono text-xs">
                            {g.mean.toLocaleString()}
                          </TableCell>
                          <TableCell className="font-mono text-xs text-muted-foreground">
                            {g.std.toLocaleString()}
                          </TableCell>
                          <TableCell className="font-mono text-xs">
                            {g.median.toLocaleString()}
                          </TableCell>
                          <TableCell className="font-mono text-xs text-muted-foreground">
                            {g.iqr.toLocaleString()}
                          </TableCell>
                          <TableCell className="font-mono text-xs text-muted-foreground">
                            {g.min.toLocaleString()} → {g.max.toLocaleString()}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>

              {cgResponse.chart && <ChartRenderer payload={cgResponse.chart} />}
            </div>
          )}
        </TabsContent>

        {/* SUBTAB 2: CORRELATE */}
        <TabsContent value="correlate" className="space-y-4">
          <Card>
            <CardContent className="pt-6">
              {corrCandidateCols.length < 2 ? (
                <p className="text-xs text-muted-foreground">
                  Cần ít nhất 2 cột số hoặc thứ tự (numeric/ordinal) để chạy phân
                  tích tương quan.
                </p>
              ) : (
                <div className="grid gap-4 sm:grid-cols-5">
                  <div className="space-y-1.5">
                    <Label className="text-xs">Chế độ phân tích</Label>
                    <Select
                      value={corrMode}
                      onValueChange={(v) => {
                        if (v === "matrix" || v === "pair") setCorrMode(v);
                      }}
                    >
                      <SelectTrigger size="sm" className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="matrix">
                          Quét toàn bảng (FDR Matrix)
                        </SelectItem>
                        <SelectItem value="pair">
                          Cặp 2 biến (95% CI + Scatter)
                        </SelectItem>
                      </SelectContent>
                    </Select>
                  </div>

                  {corrMode === "pair" && (
                    <>
                      <div className="space-y-1.5">
                        <Label className="text-xs">Biến X</Label>
                        <Select
                          value={effCorrX}
                          onValueChange={(v) => {
                            if (v) setCorrX(v);
                          }}
                        >
                          <SelectTrigger size="sm" className="w-full">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            {corrCandidateCols.map((c) => (
                              <SelectItem key={c} value={c}>
                                {c}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </div>

                      <div className="space-y-1.5">
                        <Label className="text-xs">Biến Y</Label>
                        <Select
                          value={effCorrY}
                          onValueChange={(v) => {
                            if (v) setCorrY(v);
                          }}
                        >
                          <SelectTrigger size="sm" className="w-full">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            {corrCandidateCols.map((c) => (
                              <SelectItem key={c} value={c}>
                                {c}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                      </div>
                    </>
                  )}

                  <div className="space-y-1.5">
                    <Label className="text-xs">Hệ số tương quan</Label>
                    <Select
                      value={corrMethod}
                      onValueChange={(v) => {
                        if (v) setCorrMethod(v as CorrelationMethodRequest);
                      }}
                    >
                      <SelectTrigger size="sm" className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="auto">Tự động (Auto)</SelectItem>
                        <SelectItem value="pearson">Pearson r</SelectItem>
                        <SelectItem value="spearman">Spearman ρ</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="flex items-end">
                    <Button
                      type="button"
                      className="w-full"
                      disabled={corrLoading}
                      onClick={() => void handleRunCorrelate()}
                    >
                      {corrLoading ? (
                        <>
                          <Loader2 className="size-4 animate-spin" />
                          Đang tính...
                        </>
                      ) : (
                        "Phân tích Tương quan"
                      )}
                    </Button>
                  </div>
                </div>
              )}

              {corrError && (
                <Alert variant="destructive" className="mt-4">
                  <AlertDescription className="text-xs">
                    {corrError}
                  </AlertDescription>
                </Alert>
              )}
            </CardContent>
          </Card>

          {corrResponse && (
            <div className="space-y-4">
              <Card>
                <CardHeader className="pb-3">
                  <CardTitle className="text-sm">
                    Kết quả Tương quan ({corrResponse.result.methodUsed})
                  </CardTitle>
                  <CardDescription className="text-xs text-foreground/90">
                    {corrResponse.summary}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <ProvenanceAndCaveats
                    provenance={corrResponse.provenance}
                    caveats={corrResponse.caveats}
                  />

                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Cặp biến</TableHead>
                        <TableHead>n</TableHead>
                        <TableHead>Pearson r (95% CI)</TableHead>
                        <TableHead>Spearman ρ</TableHead>
                        <TableHead>p-value</TableHead>
                        <TableHead>FDR q-value</TableHead>
                        <TableHead>Độ mạnh</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {corrResponse.result.pairs.slice(0, 15).map((p) => (
                        <TableRow key={`${p.xColumn}-${p.yColumn}`}>
                          <TableCell className="font-mono text-xs font-medium">
                            {p.xColumn} × {p.yColumn}
                          </TableCell>
                          <TableCell>{p.n}</TableCell>
                          <TableCell className="font-mono text-xs">
                            {p.pearsonR}
                            {p.ci95Low !== null && p.ci95High !== null
                              ? ` [${p.ci95Low}, ${p.ci95High}]`
                              : ""}
                          </TableCell>
                          <TableCell className="font-mono text-xs">
                            {p.spearmanRho}
                          </TableCell>
                          <TableCell className="font-mono text-xs">
                            {p.primaryPValue}
                          </TableCell>
                          <TableCell className="font-mono text-xs text-muted-foreground">
                            {p.fdrQValue ?? "—"}
                          </TableCell>
                          <TableCell>
                            <Badge
                              variant={p.significant ? "default" : "outline"}
                              className="text-[10px]"
                            >
                              {p.strength}
                              {p.significant ? " • sig" : ""}
                            </Badge>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>

              {corrResponse.chart && (
                <ChartRenderer payload={corrResponse.chart} />
              )}
            </div>
          )}
        </TabsContent>

        {/* SUBTAB 3: DETECT ANOMALY */}
        <TabsContent value="anomaly" className="space-y-4">
          <Card>
            <CardContent className="pt-6">
              {numericCols.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  Cần ít nhất 1 cột định lượng (numeric) để quét điểm bất thường.
                </p>
              ) : (
                <div className="grid gap-4 sm:grid-cols-4">
                  <div className="space-y-1.5">
                    <Label className="text-xs">Cột số cần dò (Value)</Label>
                    <Select
                      value={effAnomValue}
                      onValueChange={(v) => {
                        if (v) setAnomValueCol(v);
                      }}
                    >
                      <SelectTrigger size="sm" className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {numericCols.map((c) => (
                          <SelectItem key={c} value={c}>
                            {c}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-1.5">
                    <Label className="text-xs">Trục thời gian (tùy chọn)</Label>
                    <Select
                      value={effAnomTime}
                      onValueChange={(v) => {
                        if (v) setAnomTimeCol(v);
                      }}
                    >
                      <SelectTrigger size="sm" className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="__none__">
                          Không dùng cột thời gian
                        </SelectItem>
                        {timeCols.map((c) => (
                          <SelectItem key={c} value={c}>
                            {c}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="space-y-1.5">
                    <Label className="text-xs">Thuật toán</Label>
                    <Select
                      value={anomMethod}
                      onValueChange={(v) => {
                        if (v) setAnomMethod(v as AnomalyMethodRequest);
                      }}
                    >
                      <SelectTrigger size="sm" className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="auto">Tự động (Auto)</SelectItem>
                        <SelectItem value="mad_zscore">
                          MAD Modified Z-Score
                        </SelectItem>
                        <SelectItem value="rolling_zscore">
                          Rolling Z-Score (Chuỗi thời gian)
                        </SelectItem>
                        <SelectItem value="iqr">
                          Hàng rào Tukey 1.5×IQR
                        </SelectItem>
                      </SelectContent>
                    </Select>
                  </div>

                  <div className="flex items-end">
                    <Button
                      type="button"
                      className="w-full"
                      disabled={anomLoading}
                      onClick={() => void handleRunAnomaly()}
                    >
                      {anomLoading ? (
                        <>
                          <Loader2 className="size-4 animate-spin" />
                          Đang quét...
                        </>
                      ) : (
                        "Quét Bất thường"
                      )}
                    </Button>
                  </div>
                </div>
              )}

              {anomError && (
                <Alert variant="destructive" className="mt-4">
                  <AlertDescription className="text-xs">
                    {anomError}
                  </AlertDescription>
                </Alert>
              )}
            </CardContent>
          </Card>

          {anomResponse && (
            <div className="space-y-4">
              <Card>
                <CardHeader className="pb-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle className="text-sm">
                      Kết quả Phát hiện Bất thường (
                      {anomResponse.result.selectedMethod})
                    </CardTitle>
                    <Badge
                      variant={
                        anomResponse.result.anomalyCount > 0
                          ? "destructive"
                          : "secondary"
                      }
                    >
                      {anomResponse.result.anomalyCount} điểm bất thường (
                      {Math.round(anomResponse.result.anomalyRatio * 10000) /
                        100}
                      %)
                    </Badge>
                  </div>
                  <CardDescription className="text-xs text-foreground/90">
                    {anomResponse.summary}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <ProvenanceAndCaveats
                    provenance={anomResponse.provenance}
                    caveats={anomResponse.caveats}
                  />

                  {anomResponse.result.anomalies.length > 0 && (
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Dòng #</TableHead>
                          <TableHead>Thời gian</TableHead>
                          <TableHead>
                            Giá trị ({anomResponse.result.valueColumn})
                          </TableHead>
                          <TableHead>Điểm lệch (Score)</TableHead>
                          <TableHead>Hướng</TableHead>
                          <TableHead>Ngữ cảnh bản ghi</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {anomResponse.result.anomalies.map((a) => (
                          <TableRow key={a.rowIndex}>
                            <TableCell className="font-mono text-xs">
                              #{a.rowIndex}
                            </TableCell>
                            <TableCell className="font-mono text-xs text-muted-foreground">
                              {a.timestamp ?? "—"}
                            </TableCell>
                            <TableCell className="font-mono text-xs font-semibold">
                              {a.value.toLocaleString()}
                            </TableCell>
                            <TableCell className="font-mono text-xs">
                              {a.score}
                            </TableCell>
                            <TableCell>
                              <Badge variant="outline" className="text-[10px]">
                                {a.direction === "high" ? "Đột biến cao" : "Sụt giảm"}
                              </Badge>
                            </TableCell>
                            <TableCell className="text-xs text-muted-foreground">
                              {a.context
                                ? Object.entries(a.context)
                                    .map(([k, v]) => `${k}: ${v ?? "null"}`)
                                    .join(" • ")
                                : "—"}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  )}
                </CardContent>
              </Card>

              {anomResponse.chart && (
                <ChartRenderer payload={anomResponse.chart} />
              )}
            </div>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}
