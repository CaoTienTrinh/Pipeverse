"use client";

import { extent } from "d3-array";
import { Delaunay } from "d3-delaunay";
import { scaleLinear } from "d3-scale";
import { useMemo, useState } from "react";
import { AxisBottom, AxisLeft } from "../core/Axis";
import { formatFullNumber } from "../core/format";
import { CHART_UI_COLORS, SEMANTIC_TYPE_COLORS } from "../core/theme";
import { ChartTooltip } from "../core/Tooltip";
import { useChartSize } from "../core/useChartSize";
import type { QQPlotPayload, QQPlotPoint } from "../types";

const H = 290;
const M = { top: 14, right: 20, bottom: 38, left: 54 };

export default function QQPlot({ payload }: { payload: QQPlotPayload }) {
  const { ref, width } = useChartSize<HTMLDivElement>();
  const [hoverPt, setHoverPt] = useState<QQPlotPoint | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  const { points, line } = payload.data;
  const iw = Math.max(0, width - M.left - M.right);
  const ih = H - M.top - M.bottom;

  const [xMin, xMax] = useMemo(() => {
    if (points.length === 0) return [-2, 2];
    const [lo, hi] = extent(points, (p) => p.theoretical) as [number, number];
    return [Math.min(lo, line.minTheoretical), Math.max(hi, line.maxTheoretical)];
  }, [points, line]);

  const [yMin, yMax] = useMemo(() => {
    if (points.length === 0) return [0, 1];
    const refLow = line.intercept + line.slope * line.minTheoretical;
    const refHigh = line.intercept + line.slope * line.maxTheoretical;
    const [lo, hi] = extent(points, (p) => p.sample) as [number, number];
    const mn = Math.min(lo, refLow);
    const mx = Math.max(hi, refHigh);
    return mn === mx ? [mn - 1, mx + 1] : [mn, mx];
  }, [points, line]);

  const x = useMemo(
    () => scaleLinear().domain([xMin, xMax]).nice().range([0, iw]),
    [xMin, xMax, iw],
  );
  const y = useMemo(
    () => scaleLinear().domain([yMin, yMax]).nice().range([ih, 0]),
    [yMin, yMax, ih],
  );

  const delaunay = useMemo(() => {
    if (points.length === 0 || iw <= 0 || ih <= 0) return null;
    return Delaunay.from(
      points,
      (p) => x(p.theoretical),
      (p) => y(p.sample),
    );
  }, [points, x, y, iw, ih]);

  if (points.length === 0) return null;

  const x1 = x(line.minTheoretical);
  const y1 = y(line.intercept + line.slope * line.minTheoretical);
  const x2 = x(line.maxTheoretical);
  const y2 = y(line.intercept + line.slope * line.maxTheoretical);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-4 text-[11px] text-muted-foreground">
        <span className="inline-flex items-center gap-1.5">
          <span
            className="inline-block size-2 rounded-full"
            style={{ backgroundColor: SEMANTIC_TYPE_COLORS.numeric }}
          />
          Điểm phân vị thực tế
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span
            className="inline-block w-3.5 border-t-2 border-dashed"
            style={{ borderColor: CHART_UI_COLORS.regressionLine }}
          />
          Đường phân phối chuẩn N(0, 1)
        </span>
      </div>

      <div ref={ref} className="relative w-full" style={{ height: H }}>
        {width > 0 && (
          <svg
            width={width}
            height={H}
            role="img"
            aria-label={`QQ-Plot ${payload.title}`}
            onMouseMove={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              const mx = e.clientX - rect.left;
              const my = e.clientY - rect.top;
              setMousePos({ x: mx, y: my });
              const ix = mx - M.left;
              const iy = my - M.top;
              if (!delaunay || ix < 0 || ix > iw || iy < 0 || iy > ih) {
                setHoverPt(null);
                return;
              }
              const idx = delaunay.find(ix, iy);
              const pt = points[idx];
              if (!pt) {
                setHoverPt(null);
                return;
              }
              const dist = Math.hypot(
                x(pt.theoretical) - ix,
                y(pt.sample) - iy,
              );
              setHoverPt(dist <= 40 ? pt : null);
            }}
            onMouseLeave={() => setHoverPt(null)}
          >
            <g transform={`translate(${M.left},${M.top})`}>
              <AxisLeft scale={y} innerWidth={iw} />
              <g transform={`translate(0,${ih})`}>
                <AxisBottom
                  scale={x}
                  tickCount={Math.max(3, Math.floor(iw / 85))}
                />
                <text
                  x={iw / 2}
                  y={32}
                  textAnchor="middle"
                  fontSize={10.5}
                  fill="currentColor"
                  fillOpacity={0.65}
                >
                  Phân vị lý thuyết chuẩn tắc N(0, 1)
                </text>
              </g>

              {/* Normal Reference Line */}
              <line
                x1={x1}
                y1={y1}
                x2={x2}
                y2={y2}
                stroke={CHART_UI_COLORS.regressionLine}
                strokeWidth={1.75}
                strokeDasharray="5 4"
              />

              {/* Empirical vs Theoretical Quantiles */}
              {points.map((pt, idx) => {
                const isHovered = hoverPt === pt;
                return (
                  <circle
                    key={idx}
                    cx={x(pt.theoretical)}
                    cy={y(pt.sample)}
                    r={isHovered ? 5 : 3.2}
                    fill={SEMANTIC_TYPE_COLORS.numeric}
                    fillOpacity={isHovered ? 1 : 0.8}
                    stroke={isHovered ? "#ffffff" : "none"}
                    strokeWidth={isHovered ? 1.5 : 0}
                  />
                );
              })}
            </g>
          </svg>
        )}

        {hoverPt && (
          <ChartTooltip x={mousePos.x} y={mousePos.y} containerWidth={width}>
            <div className="font-semibold">Đối chiếu phân vị</div>
            <div className="mt-0.5 text-muted-foreground">
              Chuẩn tắc (z):{" "}
              <span className="font-medium text-foreground">
                {hoverPt.theoretical.toFixed(2)}
              </span>
            </div>
            <div className="text-muted-foreground">
              Thực nghiệm:{" "}
              <span className="font-medium text-foreground">
                {formatFullNumber(hoverPt.sample)}
              </span>
            </div>
          </ChartTooltip>
        )}
      </div>
    </div>
  );
}
