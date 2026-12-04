"use client";

import { scaleBand, scaleLinear } from "d3-scale";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  formatFullNumber,
  formatRatioPercent,
  truncateLabel,
} from "../core/format";
import { ChartTooltip } from "../core/Tooltip";
import { useChartSize } from "../core/useChartSize";
import type { MissingMatrixPayload } from "../types";

const H = 300;
const M = { top: 48, right: 16, bottom: 20, left: 56 };

interface HoverCell {
  colName: string;
  colMissingCount: number;
  colMissingRatio: number;
  rowStart: number;
  rowEnd: number;
  bandMissingRatio: number;
}

export default function MissingMatrix({
  payload,
}: {
  payload: MissingMatrixPayload;
}) {
  const { ref, width } = useChartSize<HTMLDivElement>();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [hover, setHover] = useState<HoverCell | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  const { columns, grid, rowSpan } = payload.data;
  const iw = Math.max(0, width - M.left - M.right);
  const ih = H - M.top - M.bottom;

  const colScale = useMemo(
    () =>
      scaleBand<string>()
        .domain(columns.map((c) => c.name))
        .range([M.left, M.left + iw])
        .paddingInner(0.08),
    [columns, iw],
  );

  const rowScale = useMemo(
    () =>
      scaleLinear()
        .domain([0, Math.max(1, grid.length)])
        .range([M.top, M.top + ih]),
    [grid.length, ih],
  );

  // Paint high-DPI Canvas using D3 scales
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || width <= 0 || columns.length === 0 || grid.length === 0) {
      return;
    }
    const dpr = window.devicePixelRatio || 1;
    canvas.width = width * dpr;
    canvas.height = H * dpr;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.scale(dpr, dpr);
    const isDark = document.documentElement.classList.contains("dark");
    ctx.fillStyle = isDark ? "#0c0f17" : "#f8fafc";
    ctx.fillRect(0, 0, width, H);

    const bw = colScale.bandwidth();
    const bandH = Math.max(1, ih / grid.length);
    const showColLabels = bw >= 34;

    // Column headers + mini missing ratio bar
    ctx.font = "11px ui-sans-serif, system-ui, sans-serif";
    ctx.textAlign = "center";

    columns.forEach((col) => {
      const cx = colScale(col.name) ?? 0;
      // Top mini-bar background
      ctx.fillStyle = isDark ? "#1e293b" : "#e2e8f0";
      ctx.fillRect(cx, 24, bw, 8);
      // Missing ratio fill (rose-400)
      if (col.missingRatio > 0) {
        ctx.fillStyle = "#fb7185";
        ctx.fillRect(cx, 24, Math.max(2, bw * col.missingRatio), 8);
      }
      if (showColLabels) {
        ctx.fillStyle = isDark ? "#cbd5e1" : "#334155";
        ctx.fillText(
          truncateLabel(col.name, Math.max(4, Math.floor((bw - 4) / 6.8))),
          cx + bw / 2,
          16,
        );
      }
    });

    // Row index ticks on left
    ctx.textAlign = "right";
    ctx.fillStyle = isDark ? "#94a3b8" : "#64748b";
    const tickCount = Math.min(5, grid.length);
    for (let t = 0; t <= tickCount; t++) {
      const bandIdx = Math.floor((t / tickCount) * (grid.length - 1));
      const yPos = rowScale(bandIdx);
      const rowNum = Math.min(payload.stats.totalRows, bandIdx * rowSpan + 1);
      ctx.fillText(`#${rowNum}`, M.left - 8, yPos + 4);
    }

    // Matrix bands: present = slate-800/200, missing intensity = rose
    for (let r = 0; r < grid.length; r++) {
      const yPos = rowScale(r);
      const rowVals = grid[r];
      for (let c = 0; c < columns.length; c++) {
        const cx = colScale(columns[c].name) ?? 0;
        const miss = rowVals[c] ?? 0;
        if (miss <= 0) {
          ctx.fillStyle = isDark ? "#1e293b" : "#e2e8f0";
        } else {
          const alpha = 0.35 + 0.65 * miss;
          ctx.fillStyle = `rgba(251, 113, 133, ${alpha.toFixed(2)})`;
        }
        ctx.fillRect(cx, yPos, bw, Math.max(1, bandH - 0.5));
      }
    }
  }, [width, columns, grid, colScale, rowScale, ih, payload.stats.totalRows, rowSpan]);

  if (columns.length === 0 || grid.length === 0) return null;

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-4 text-xs text-muted-foreground">
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block size-2.5 rounded-xs bg-slate-800 border border-border" />
          Đủ dữ liệu
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block size-2.5 rounded-xs bg-rose-400" />
          Ô bị thiếu (null / trống)
        </span>
      </div>

      <div ref={ref} className="relative w-full" style={{ height: H }}>
        {width > 0 && (
          <canvas
            ref={canvasRef}
            style={{ width, height: H }}
            className="rounded-md"
            aria-label={`Missing Matrix ${payload.title}`}
            onMouseMove={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              const mx = e.clientX - rect.left;
              const my = e.clientY - rect.top;
              setMousePos({ x: mx, y: my });

              if (my < M.top || my > M.top + ih || mx < M.left || mx > M.left + iw) {
                setHover(null);
                return;
              }
              const bandIdx = Math.min(
                grid.length - 1,
                Math.max(0, Math.floor(rowScale.invert(my))),
              );
              const hitColIdx = columns.findIndex((c) => {
                const start = colScale(c.name) ?? 0;
                return mx >= start && mx <= start + colScale.bandwidth();
              });
              if (hitColIdx < 0) {
                setHover(null);
                return;
              }
              const colInfo = columns[hitColIdx];
              const rStart = bandIdx * rowSpan + 1;
              const rEnd = Math.min(
                payload.stats.totalRows,
                (bandIdx + 1) * rowSpan,
              );
              setHover({
                colName: colInfo.name,
                colMissingCount: colInfo.missingCount,
                colMissingRatio: colInfo.missingRatio,
                rowStart: rStart,
                rowEnd: rEnd,
                bandMissingRatio: grid[bandIdx]?.[hitColIdx] ?? 0,
              });
            }}
            onMouseLeave={() => setHover(null)}
          />
        )}

        {hover && (
          <ChartTooltip x={mousePos.x} y={mousePos.y} containerWidth={width}>
            <div className="font-semibold">Cột: {hover.colName}</div>
            <div className="mt-0.5 text-muted-foreground">
              Dòng #{formatFullNumber(hover.rowStart)}
              {hover.rowEnd > hover.rowStart
                ? ` – #${formatFullNumber(hover.rowEnd)}`
                : ""}
              :{" "}
              <span className="font-medium text-foreground">
                {hover.bandMissingRatio > 0
                  ? `Thiếu ${formatRatioPercent(hover.bandMissingRatio)}`
                  : "Đầy đủ"}
              </span>
            </div>
            <div className="text-muted-foreground">
              Tổng thiếu toàn cột:{" "}
              <span className="font-medium text-foreground">
                {formatFullNumber(hover.colMissingCount)} (
                {formatRatioPercent(hover.colMissingRatio)})
              </span>
            </div>
          </ChartTooltip>
        )}
      </div>
    </div>
  );
}
