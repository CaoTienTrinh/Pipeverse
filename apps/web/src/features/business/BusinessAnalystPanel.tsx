"use client";

import type {
  BusinessAnalysisReport,
  BusinessColumnMapping,
} from "@pipeverse/contracts";
import {
  AlertCircle,
  Briefcase,
  Lightbulb,
  Loader2,
  RefreshCw,
  TrendingDown,
  TrendingUp,
  Users,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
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
import { ChartRenderer } from "@/features/charts/ChartRenderer";
import { formatFullNumber, formatRatioPercent } from "@/features/charts/core/format";
import { api, type DatasetColumnItem } from "@/lib/api";

const NONE_COL = "__none__";

export function BusinessAnalystPanel({
  datasetId,
  versionId,
  columns,
}: {
  datasetId: string;
  versionId?: string | null;
  columns: DatasetColumnItem[];
}) {
  const reqSeqRef = useRef(0);
  const [report, setReport] = useState<BusinessAnalysisReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [revCol, setRevCol] = useState<string>(NONE_COL);
  const [timeCol, setTimeCol] = useState<string>(NONE_COL);
  const [prodCol, setProdCol] = useState<string>(NONE_COL);
  const [custCol, setCustCol] = useState<string>(NONE_COL);
  const [productChartView, setProductChartView] = useState<"bar" | "treemap">(
    "treemap",
  );

  const executeAnalysis = useCallback(
    async (override?: BusinessColumnMapping) => {
      const seq = ++reqSeqRef.current;
      setLoading(true);
      setError(null);
      try {
        const res = await api.runBusinessAnalysis(datasetId, override);
        if (seq !== reqSeqRef.current) return;
        setReport(res);
        setRevCol(res.appliedMapping.revenueColumn ?? NONE_COL);
        setTimeCol(res.appliedMapping.timeColumn ?? NONE_COL);
        setProdCol(res.appliedMapping.productColumn ?? NONE_COL);
        setCustCol(res.appliedMapping.customerColumn ?? NONE_COL);
      } catch (err) {
        if (seq !== reqSeqRef.current) return;
        setError(
          err instanceof Error
            ? err.message
            : "Không thể chạy phân tích kinh doanh",
        );
      } finally {
        if (seq === reqSeqRef.current) {
          setLoading(false);
        }
      }
    },
    [datasetId],
  );

  useEffect(() => {
    let active = true;
    Promise.resolve().then(() => {
      if (active) void executeAnalysis();
    });
    return () => {
      active = false;
    };
  }, [executeAnalysis, versionId]);

  function handleRecompute() {
    executeAnalysis({
      revenueColumn: revCol,
      timeColumn: timeCol,
      productColumn: prodCol,
      customerColumn: custCol,
    });
  }

  const unitSuffix = report?.kpis.currencyUnit
    ? ` ${report.kpis.currencyUnit}`
    : "";

  return (
    <div className="space-y-6">
      {/* Column Role Mapping Bar */}
      <Card>
        <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <Briefcase className="size-4" />
              Ánh xạ vai trò cột Kinh doanh (Tự động từ Tầng 2)
            </CardTitle>
            <CardDescription>
              Hệ thống tự nhận diện cột tiền tệ (`currency`), thời gian, sản
              phẩm và mã khách hàng. Bạn có thể đổi lại nếu cần.
            </CardDescription>
          </div>
          <Button size="sm" onClick={handleRecompute} disabled={loading}>
            <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} />
            Tính lại báo cáo
          </Button>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-1.5">
            <Label>Cột Doanh thu / Giá trị</Label>
            <Select value={revCol} onValueChange={(v) => v && setRevCol(v)}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={NONE_COL}>(Không có)</SelectItem>
                {columns.map((c) => (
                  <SelectItem key={c.id} value={c.name}>
                    {c.name} ({c.effectiveSubType ?? c.effectiveType})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1.5">
            <Label>Cột Thời gian</Label>
            <Select value={timeCol} onValueChange={(v) => v && setTimeCol(v)}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={NONE_COL}>(Không có)</SelectItem>
                {columns.map((c) => (
                  <SelectItem key={c.id} value={c.name}>
                    {c.name} ({c.effectiveSubType ?? c.effectiveType})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1.5">
            <Label>Cột Sản phẩm / Danh mục</Label>
            <Select value={prodCol} onValueChange={(v) => v && setProdCol(v)}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={NONE_COL}>(Không có)</SelectItem>
                {columns.map((c) => (
                  <SelectItem key={c.id} value={c.name}>
                    {c.name} ({c.effectiveSubType ?? c.effectiveType})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1.5">
            <Label>Cột Khách hàng (RFM)</Label>
            <Select value={custCol} onValueChange={(v) => v && setCustCol(v)}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value={NONE_COL}>(Không có)</SelectItem>
                {columns.map((c) => (
                  <SelectItem key={c.id} value={c.name}>
                    {c.name} ({c.effectiveSubType ?? c.effectiveType})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </CardContent>
      </Card>

      {loading && (
        <Card>
          <CardContent className="flex h-48 items-center justify-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" />
            Đang tổng hợp KPI doanh nghiệp, Pareto 80/20 và phân khúc RFM...
          </CardContent>
        </Card>
      )}

      {error && !loading && (
        <Alert variant="destructive">
          <AlertCircle className="size-4" />
          <AlertTitle>Lỗi phân tích kinh doanh</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {report && !loading && (
        <>
          {/* Executive Plain-Language Insights */}
          {report.insights.length > 0 && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Lightbulb className="size-4 text-amber-400" />
                  Nhận định nhanh cho Chủ doanh nghiệp
                </CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2 text-sm">
                  {report.insights.map((line, i) => (
                    <li
                      key={i}
                      className="rounded-lg border border-border bg-muted/30 px-3.5 py-2"
                    >
                      {line}
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}

          {/* 4 Business KPIs */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Tổng Doanh thu</CardDescription>
                <CardTitle className="text-2xl">
                  {report.kpis.totalRevenue !== null
                    ? `${formatFullNumber(report.kpis.totalRevenue)}${unitSuffix}`
                    : "—"}
                </CardTitle>
              </CardHeader>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Giá trị đơn trung bình (AOV)</CardDescription>
                <CardTitle className="text-2xl">
                  {report.kpis.avgOrderValue !== null
                    ? `${formatFullNumber(report.kpis.avgOrderValue)}${unitSuffix}`
                    : "—"}
                </CardTitle>
              </CardHeader>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Số đơn / Khách hàng duy nhất</CardDescription>
                <CardTitle className="text-2xl">
                  {formatFullNumber(report.kpis.totalOrders)}
                  {report.kpis.uniqueCustomers !== null && (
                    <span className="ml-2 text-sm font-normal text-muted-foreground">
                      ({formatFullNumber(report.kpis.uniqueCustomers)} khách)
                    </span>
                  )}
                </CardTitle>
              </CardHeader>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Tăng trưởng nửa kỳ gần đây</CardDescription>
                <CardTitle className="flex items-center gap-2 text-2xl">
                  {report.kpis.periodGrowthPct !== null ? (
                    <>
                      {report.kpis.periodGrowthPct >= 0 ? (
                        <TrendingUp className="size-5 text-emerald-400" />
                      ) : (
                        <TrendingDown className="size-5 text-rose-400" />
                      )}
                      <span>
                        {report.kpis.periodGrowthPct > 0 ? "+" : ""}
                        {report.kpis.periodGrowthPct}%
                      </span>
                    </>
                  ) : (
                    "—"
                  )}
                </CardTitle>
              </CardHeader>
            </Card>
          </div>

          {/* Time Rhythm + Top Products Charts */}
          {report.timeRhythm?.chart && (
            <div className="space-y-4">
              <ChartRenderer payload={report.timeRhythm.chart} />
              {report.timeRhythm.weekdayBreakdown.length > 0 && (
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm">
                      Nhịp bán theo Thứ trong tuần
                      {report.timeRhythm.peakHour !== null
                        ? ` • Giờ cao điểm: ${report.timeRhythm.peakHour}:00`
                        : ""}
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <div className="grid gap-2 sm:grid-cols-4 lg:grid-cols-7">
                      {report.timeRhythm.weekdayBreakdown.map((wd) => (
                        <div
                          key={wd.weekday}
                          className="rounded-lg border border-border bg-muted/25 p-2.5 text-xs"
                        >
                          <div className="font-medium">{wd.weekday}</div>
                          <div className="mt-1 text-foreground">
                            {formatFullNumber(wd.revenue)}
                            {unitSuffix}
                          </div>
                          <div className="text-[11px] text-muted-foreground">
                            {wd.orders} đơn
                          </div>
                        </div>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              )}
            </div>
          )}

          {/* Pareto 80/20 Products */}
          {report.topProducts && (
            <div className="space-y-3">
              {report.topProducts.treemapChart && (
                <div className="flex items-center justify-end gap-1.5">
                  <Button
                    size="xs"
                    variant={productChartView === "treemap" ? "default" : "outline"}
                    onClick={() => setProductChartView("treemap")}
                  >
                    Treemap Tỷ trọng (d3-hierarchy)
                  </Button>
                  <Button
                    size="xs"
                    variant={productChartView === "bar" ? "default" : "outline"}
                    onClick={() => setProductChartView("bar")}
                  >
                    Bar Chart Tần suất
                  </Button>
                </div>
              )}

              <div className="grid gap-4 lg:grid-cols-2">
                <ChartRenderer
                  payload={
                    productChartView === "treemap" &&
                    report.topProducts.treemapChart
                      ? report.topProducts.treemapChart
                      : report.topProducts.chart
                  }
                />

                <Card>
                <CardHeader>
                  <CardTitle className="text-base">
                    Đóng góp Pareto 80/20 ({report.topProducts.pareto80Count}/
                    {report.topProducts.totalProducts} mặt hàng đầu ≥ 80%)
                  </CardTitle>
                  <CardDescription>
                    Ưu tiên đảm bảo tồn kho và chất lượng cho nhóm sản phẩm kéo
                    doanh thu chính.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Sản phẩm / Nhóm</TableHead>
                        <TableHead>Đóng góp</TableHead>
                        <TableHead>Tỷ trọng</TableHead>
                        <TableHead>Tích lũy</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {report.topProducts.items.map((it) => (
                        <TableRow key={it.name}>
                          <TableCell className="font-medium text-xs">
                            {it.name}
                          </TableCell>
                          <TableCell className="text-xs">
                            {formatFullNumber(it.revenue)}
                            {unitSuffix}
                          </TableCell>
                          <TableCell className="text-xs">
                            {formatRatioPercent(it.share)}
                          </TableCell>
                          <TableCell>
                            <Badge
                              variant={
                                it.cumulativeShare <= 0.85
                                  ? "default"
                                  : "outline"
                              }
                            >
                              {formatRatioPercent(it.cumulativeShare)}
                            </Badge>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
              </div>
            </div>
          )}

          {/* Customer RFM & At-Risk Churn Table */}
          {report.customerRfm && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Users className="size-4" />
                  Phân khúc Khách hàng RFM & Cảnh báo Rời bỏ
                </CardTitle>
                <CardDescription>
                  Trả lời câu hỏi &ldquo;Khách nào là VIP? Khách nào sắp bỏ
                  đi?&rdquo; dựa trên Recency, Frequency, Monetary.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-5">
                {report.customerRfm.segmentChart && (
                  <ChartRenderer payload={report.customerRfm.segmentChart} />
                )}

                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {report.customerRfm.segments.map((seg) => (
                    <div
                      key={seg.segment}
                      className="rounded-lg border border-border bg-muted/30 p-3.5"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-medium">{seg.segment}</span>
                        <Badge variant="secondary">
                          {formatRatioPercent(seg.share)}
                        </Badge>
                      </div>
                      <div className="mt-1.5 text-xl font-semibold">
                        {formatFullNumber(seg.count)} khách
                      </div>
                      <div className="mt-0.5 text-xs text-muted-foreground">
                        Chi tiêu TB: {formatFullNumber(seg.avgSpend)}
                        {unitSuffix}
                      </div>
                    </div>
                  ))}
                </div>

                {report.customerRfm.atRiskCustomers.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-xs font-semibold uppercase text-muted-foreground">
                      Khách hàng có nguy cơ rời bỏ cần chăm sóc lại
                    </h4>
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>Mã / Tên Khách</TableHead>
                          <TableHead>Số ngày chưa quay lại</TableHead>
                          <TableHead>Số đơn đã mua</TableHead>
                          <TableHead>Tổng chi tiêu</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {report.customerRfm.atRiskCustomers.map((c) => (
                          <TableRow key={c.customerId}>
                            <TableCell className="font-medium text-xs">
                              {c.customerId}
                            </TableCell>
                            <TableCell className="text-xs text-amber-400">
                              {c.lastSeenDays} ngày
                            </TableCell>
                            <TableCell className="text-xs">{c.orders}</TableCell>
                            <TableCell className="text-xs">
                              {formatFullNumber(c.totalSpend)}
                              {unitSuffix}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
