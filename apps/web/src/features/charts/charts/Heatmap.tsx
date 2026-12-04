"use client";

import { scaleBand, scaleSequential } from "d3-scale";
import { interpolateRdBu, interpolateYlGnBu } from "d3-scale-chromatic";
import { useState } from "react";
import { formatCompactNumber, formatFullNumber, truncateLabel } from "../core/format";
import { ChartTooltip } from "../core/Tooltip";
import { useChartSize } from "../core/useChartSize";
import type { HeatmapCell, HeatmapPayload } from "../types";

export default function Heatmap({ payload }: { payload: HeatmapPayload }) {
  const { ref, width } = useChartSize<HTMLDivElement>();
  const [hoverCell, setHoverCell] = useState<HeatmapCell | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  const { mode, xLabels, yLabels, cells } = payload.data;
  if (xLabels.length === 0 || yLabels.length === 0) return null;

  const leftM = width > 0 ? Math.min(114, Math.max(76, Math.floor(width * 0.22))) : 100;
  const estIw = Math.max(0, width - leftM - 16);
  const estBw = xLabels.length > 0 ? estIw / xLabels.length : 80;
  const rotateX = xLabels.length > 4 || estBw < 76;

  const M = { top: 12, right: 16, bottom: rotateX ? 68 : 34, left: leftM };
  const rowH = Math.max(28, Math.min(44, Math.floor(300 / yLabels.length)));
  const H = Math.max(220, yLabels.length * rowH + M.top + M.bottom);

  const iw = Math.max(0, width - M.left - M.right);
  const ih = H - M.top - M.bottom;

  const xBand = scaleBand<string>().domain(xLabels).range([0, iw]).padding(0.06);
  const yBand = scaleBand<string>().domain(yLabels).range([0, ih]).padding(0.06);

  const maxV = Math.max(payload.stats.maxValue, 1);
  const minV = payload.stats.minValue;

  const corrScale = scaleSequential(interpolateRdBu).domain([-1, 1]);
  const seqScale = scaleSequential(interpolateYlGnBu).domain([
    Math.min(0, minV),
    maxV > minV ? maxV : minV + 1,
  ]);

  const showCellText = xBand.bandwidth() >= 38 && yBand.bandwidth() >= 22;

  return (
    <div className="space-y-2">
      {/* Compact Color Scale Bar */}
      <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
        <span>
          {mode === "correlation" ? "Hệ số tương quan Pearson (r)" : "Thang mật độ / giá trị"}
        </span>
        <div className="flex items-center gap-1.5">
          <span>
            {mode === "correlation" ? "-1,0" : formatCompactNumber(Math.min(0, minV))}
          </span>
          <span
            className="inline-block h-2 w-24 rounded-full"
            style={{
              background:
                mode === "correlation"
                  ? "linear-gradient(90deg, #b2182b 0%, #f7f7f7 50%, #2166ac 100%)"
                  : "linear-gradient(90deg, #ffffd9 0%, #41b6c4 50%, #081d58 100%)",
            }}
          />
          <span>
            {mode === "correlation" ? "+1,0" : formatCompactNumber(maxV)}
          </span>
        </div>
      </div>

      <div ref={ref} className="relative w-full" style={{ height: H }}>
        {width > 0 && (
          <svg
            width={width}
            height={H}
            role="img"
            aria-label={`Heatmap ${payload.title}`}
            onMouseMove={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              setMousePos({ x: e.clientX - rect.left, y: e.clientY - rect.top });
            }}
          >
            <g transform={`translate(${M.left},${M.top})`}>
              {/* Y Labels */}
              {yLabels.map((yl) => (
                <text
                  key={yl}
                  x={-8}
                  y={(yBand(yl) ?? 0) + yBand.bandwidth() / 2}
                  dy="0.32em"
                  textAnchor="end"
                  fontSize={11}
                  fill="currentColor"
                  fillOpacity={0.88}
                >
                  {truncateLabel(yl, Math.max(8, Math.floor(leftM / 7.5)))}
                </text>
              ))}

              {/* X Labels */}
              {xLabels.map((xl) => {
                const cx = (xBand(xl) ?? 0) + xBand.bandwidth() / 2;
                return (
                  <text
                    key={xl}
                    transform={`translate(${cx}, ${ih + 14})${rotateX ? " rotate(-28)" : ""}`}
                    textAnchor={rotateX ? "end" : "middle"}
                    fontSize={11}
                    fill="currentColor"
                    fillOpacity={0.85}
                  >
                    {truncateLabel(xl, rotateX ? 14 : 12)}
                  </text>
                );
              })}

              {/* Matrix Cells */}
              {cells.map((cell) => {
                const cx = xBand(cell.x) ?? 0;
                const cy = yBand(cell.y) ?? 0;
                const bw = xBand.bandwidth();
                const bh = yBand.bandwidth();
                const bg =
                  mode === "correlation"
                    ? corrScale(cell.value)
                    : seqScale(cell.value);
                const isDarkBg =
                  mode === "correlation"
                    ? Math.abs(cell.value) > 0.48
                    : cell.value > (minV + maxV) * 0.52;

                return (
                  <g
                    key={`${cell.y}::${cell.x}`}
                    onMouseEnter={() => setHoverCell(cell)}
                    onMouseLeave={() => setHoverCell(null)}
                  >
                    <rect
                      x={cx}
                      y={cy}
                      width={bw}
                      height={bh}
                      rx={3}
                      fill={bg}
                      stroke={hoverCell === cell ? "#ffffff" : "none"}
                      strokeWidth={hoverCell === cell ? 1.5 : 0}
                    />
                    {showCellText && (
                      <text
                        x={cx + bw / 2}
                        y={cy + bh / 2}
                        dy="0.34em"
                        textAnchor="middle"
                        fontSize={10.5}
                        fontWeight={500}
                        fill={isDarkBg ? "#f8fafc" : "#0f172a"}
                        pointerEvents="none"
                      >
                        {mode === "correlation"
                          ? cell.value.toFixed(2)
                          : formatCompactNumber(cell.value)}
                      </text>
                    )}
                  </g>
                );
              })}
            </g>
          </svg>
        )}

        {hoverCell && (
          <ChartTooltip x={mousePos.x} y={mousePos.y} containerWidth={width}>
            <div className="font-semibold">
              {hoverCell.y} × {hoverCell.x}
            </div>
            <div className="mt-0.5 text-muted-foreground">
              {mode === "correlation"
                ? "Pearson r: "
                : payload.stats.metric === "mean"
                  ? "Trung bình: "
                  : "Số bản ghi: "}
              <span className="font-semibold text-foreground">
                {mode === "correlation"
                  ? hoverCell.value.toFixed(3)
                  : formatFullNumber(hoverCell.value)}
              </span>
            </div>
            <div className="text-muted-foreground">
              Cỡ mẫu: {formatFullNumber(hoverCell.count)}
            </div>
          </ChartTooltip>
        )}
      </div>
    </div>
  );
}
