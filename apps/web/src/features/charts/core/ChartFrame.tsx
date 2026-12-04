"use client";

import { Download, Table2, BarChart3 } from "lucide-react";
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

  const safeSlug = payload.title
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
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle className="text-base">{payload.title}</CardTitle>
            <Badge variant="outline" className="uppercase">
              {payload.type}
            </Badge>
            {payload.hints?.scale === "log" && (
              <Badge variant="secondary">
                Gợi ý thang log ({payload.hints.reason ?? "lệch cao"})
              </Badge>
            )}
          </div>
          {payload.subtitle && (
            <CardDescription>{payload.subtitle}</CardDescription>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {supportsLogToggle && (
            <Button
              variant={useLogScale ? "default" : "outline"}
              size="xs"
              onClick={() =>
                setLogOverride({ key: payloadKey, value: !useLogScale })
              }
            >
              Thang Log
            </Button>
          )}

          <Button
            variant="outline"
            size="xs"
            onClick={() => setShowTable((v) => !v)}
          >
            {showTable ? (
              <>
                <BarChart3 className="size-3" />
                Xem biểu đồ
              </>
            ) : (
              <>
                <Table2 className="size-3" />
                Xem bảng
              </>
            )}
          </Button>

          {!showTable && (
            <>
              <Button
                variant="outline"
                size="xs"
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
              {!isCanvasOnly && (
                <Button
                  variant="outline"
                  size="xs"
                  onClick={() => exportSvgElement(getSvg(), `${safeSlug}.svg`)}
                >
                  SVG
                </Button>
              )}
            </>
          )}

          <Button
            variant="outline"
            size="xs"
            onClick={() => exportPayloadCsv(payload, `${safeSlug}.csv`)}
          >
            CSV
          </Button>
        </div>
      </CardHeader>

      <CardContent>
        {payload.meta.rowsUsed === 0 ? (
          <div className="flex h-52 items-center justify-center rounded-lg border border-dashed border-border text-sm text-muted-foreground">
            Không có dữ liệu hợp lệ để vẽ biểu đồ cho cột này.
          </div>
        ) : showTable && tableData ? (
          <div className="max-h-80 overflow-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  {tableData.headers.map((h) => (
                    <TableHead key={h}>{h}</TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {tableData.rows.map((row, rIdx) => (
                  <TableRow key={rIdx}>
                    {row.map((cell, cIdx) => (
                      <TableCell key={cIdx} className="text-xs">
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
      </CardContent>
    </Card>
  );
}
