"use client";

import { BarChart3, Download, Table2 } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { ChartPayload } from "../types";
import {
  exportPayloadCsv,
  exportPngFromCanvas,
  exportPngFromSvg,
  exportSvgElement,
  payloadToTableRows,
} from "./export";

export interface ChartRenderContext {
  useLogScale: boolean;
}

const CHART_TYPE_LABELS: Record<ChartPayload["type"], string> = {
  histogram: "Histogram",
  boxplot: "BoxPlot",
  bar: "Bar",
  timeseries: "Time Series",
  scatter: "Scatter",
  heatmap: "Heatmap",
  treemap: "Treemap",
  donut: "Donut",
  likert: "Likert",
  qqplot: "QQ-Plot",
  missing_matrix: "Missing Matrix",
};

export function ChartFrame({
  payload,
  children,
}: {
  payload: ChartPayload;
  children: (ctx: ChartRenderContext) => ReactNode;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [showTable, setShowTable] = useState(false);
  const payloadKey = `${payload.type}:${payload.title}:${payload.columns.map((c) => c.name).join(",")}`;
  const [logOverride, setLogOverride] = useState<{
    key: string;
    value: boolean;
  } | null>(null);
  const useLogScale =
    logOverride?.key === payloadKey
      ? logOverride.value
      : payload.hints?.scale === "log";

  const safeSlug =
    payload.title
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "") || payload.type;

  const getSvg = () =>
    containerRef.current?.querySelector("svg") as SVGSVGElement | null;
  const getCanvas = () =>
    containerRef.current?.querySelector("canvas") as HTMLCanvasElement | null;

  const isCanvasOnly = payload.type === "missing_matrix";
  const supportsLogToggle = payload.type === "histogram";
  const tableData = showTable ? payloadToTableRows(payload) : null;

  return (
    <Card className="flex h-full flex-col border-border/80">
      <CardHeader className="space-y-2 pb-3">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap items-center gap-1.5">
              <CardTitle className="truncate text-[15px] font-semibold leading-snug">
                {payload.title}
              </CardTitle>
              <Badge
                variant="outline"
                className="h-5 px-1.5 text-[10px] font-medium uppercase tracking-wide"
              >
                {CHART_TYPE_LABELS[payload.type]}
              </Badge>
            </div>
            {payload.subtitle && (
              <CardDescription className="line-clamp-1 text-xs">
                {payload.subtitle}
              </CardDescription>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1">
            {supportsLogToggle && (
              <Button
                variant={useLogScale ? "default" : "outline"}
                size="xs"
                className="h-7 px-2 text-[11px]"
                title={
                  payload.hints?.reason
                    ? `Gợi ý thang log (${payload.hints.reason})`
                    : "Chuyển thang đo Log"
                }
                onClick={() =>
                  setLogOverride({ key: payloadKey, value: !useLogScale })
                }
              >
                Log
              </Button>
            )}

            <Button
              variant={showTable ? "secondary" : "outline"}
              size="xs"
              className="h-7 px-2 text-[11px]"
              onClick={() => setShowTable((v) => !v)}
            >
              {showTable ? (
                <>
                  <BarChart3 className="size-3" />
                  Đồ thị
                </>
              ) : (
                <>
                  <Table2 className="size-3" />
                  Bảng
                </>
              )}
            </Button>

            {!showTable && (
              <Button
                variant="outline"
                size="xs"
                className="h-7 px-2 text-[11px]"
                title="Tải ảnh PNG độ phân giải 2x"
                onClick={() => {
                  const canvas = getCanvas();
                  if (canvas) {
                    exportPngFromCanvas(canvas, `${safeSlug}.png`);
                  } else {
                    exportPngFromSvg(getSvg(), `${safeSlug}.png`);
                  }
                }}
              >
                <Download className="size-3" />
                PNG
              </Button>
            )}

            {!showTable && !isCanvasOnly && (
              <Button
                variant="ghost"
                size="xs"
                className="h-7 px-1.5 text-[11px] text-muted-foreground"
                title="Tải vector SVG"
                onClick={() => exportSvgElement(getSvg(), `${safeSlug}.svg`)}
              >
                SVG
              </Button>
            )}

            <Button
              variant="ghost"
              size="xs"
              className="h-7 px-1.5 text-[11px] text-muted-foreground"
              title="Tải dữ liệu CSV"
              onClick={() => exportPayloadCsv(payload, `${safeSlug}.csv`)}
            >
              CSV
            </Button>
          </div>
        </div>
      </CardHeader>

      <CardContent className="flex flex-1 flex-col justify-between pt-0">
        {payload.meta.rowsUsed === 0 ? (
          <div className="flex h-56 items-center justify-center rounded-lg border border-dashed border-border text-sm text-muted-foreground">
            Không có dữ liệu hợp lệ để vẽ biểu đồ.
          </div>
        ) : showTable && tableData ? (
          <div className="max-h-72 overflow-auto rounded-md border border-border/60">
            <Table>
              <TableHeader>
                <TableRow>
                  {tableData.headers.map((h) => (
                    <TableHead key={h} className="whitespace-nowrap text-xs">
                      {h}
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {tableData.rows.map((row, rIdx) => (
                  <TableRow key={rIdx}>
                    {row.map((cell, cIdx) => (
                      <TableCell
                        key={cIdx}
                        className="whitespace-nowrap text-xs"
                      >
                        {cell}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        ) : (
          <div ref={containerRef}>{children({ useLogScale })}</div>
        )}

        {payload.meta.rowsUsed > 0 && (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border/50 pt-2 text-[11px] text-muted-foreground">
            <span className="truncate">
              {payload.columns.length > 0
                ? payload.columns
                    .map((c) => `${c.name}${c.unit ? ` (${c.unit})` : ""}`)
                    .join(" × ")
                : "Toàn bộ bảng dữ liệu"}
            </span>
            <span className="shrink-0 tabular-nums">
              {payload.meta.rowsUsed.toLocaleString("vi-VN")} bản ghi
              {payload.meta.sampled ? " • Đã lấy mẫu đại diện" : ""}
              {payload.hints?.scale === "log" ? " • Gợi ý thang Log" : ""}
            </span>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
