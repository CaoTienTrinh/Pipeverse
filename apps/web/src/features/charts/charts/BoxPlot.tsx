"use client";

import { max, min } from "d3-array";
import { scaleBand, scaleLinear } from "d3-scale";
import { useState } from "react";
import { AxisBottom, AxisLeftBand } from "../core/Axis";
import { formatFullNumber } from "../core/format";
import { CHART_UI_COLORS, SEMANTIC_TYPE_COLORS } from "../core/theme";
import { ChartTooltip } from "../core/Tooltip";
import { useChartSize } from "../core/useChartSize";
import type { BoxPlotPayload } from "../types";

export default function BoxPlot({ payload }: { payload: BoxPlotPayload }) {
  const { ref, width } = useChartSize<HTMLDivElement>();
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  const { groups } = payload.data;
  if (groups.length === 0) return null;

  const leftM =
    width > 0 ? Math.min(126, Math.max(84, Math.floor(width * 0.26))) : 115;
  const M = { top: 14, right: 18, bottom: 32, left: leftM };
  const H = Math.max(160, groups.length * 46 + M.top + M.bottom);
  const iw = Math.max(0, width - M.left - M.right);
  const ih = H - M.top - M.bottom;

  const allLows = groups.flatMap((g) => [g.whiskerLow, ...g.outliers]);
  const allHighs = groups.flatMap((g) => [g.whiskerHigh, ...g.outliers]);
  const xMin = min(allLows) ?? 0;
  const xMax = max(allHighs) ?? 1;
  const pad = xMax === xMin ? 1 : (xMax - xMin) * 0.05;

  const x = scaleLinear()
    .domain([xMin - pad, xMax + pad])
    .nice()
    .range([0, iw]);

  const y = scaleBand<string>()
    .domain(groups.map((g) => g.group))
    .range([0, ih])
    .padding(0.35);

  const hovered = hoverIdx !== null ? groups[hoverIdx] : null;

  return (
    <div ref={ref} className="relative w-full" style={{ height: H }}>
      {width > 0 && (
        <svg
          width={width}
          height={H}
          role="img"
          aria-label={`Boxplot ${payload.title}`}
          onMouseMove={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            setMousePos({ x: e.clientX - rect.left, y: e.clientY - rect.top });
          }}
        >
          <g transform={`translate(${M.left},${M.top})`}>
            <AxisLeftBand
              scale={y}
              maxChars={Math.max(10, Math.floor(leftM / 7.2))}
            />
            <g transform={`translate(0,${ih})`}>
              <AxisBottom
                scale={x}
                tickCount={Math.max(3, Math.floor(iw / 85))}
              />
            </g>

            {groups.map((g, idx) => {
              const gy = y(g.group) ?? 0;
              const bh = y.bandwidth();
              const cy = gy + bh / 2;
              const xWL = x(g.whiskerLow);
              const xQ1 = x(g.q1);
              const xMed = x(g.median);
              const xQ3 = x(g.q3);
              const xWH = x(g.whiskerHigh);

              return (
                <g
                  key={g.group}
                  onMouseEnter={() => setHoverIdx(idx)}
                  onMouseLeave={() => setHoverIdx(null)}
                  className="cursor-pointer"
                >
                  {/* Whisker horizontal line */}
                  <line
                    x1={xWL}
                    x2={xWH}
                    y1={cy}
                    y2={cy}
                    stroke="currentColor"
                    strokeOpacity={0.65}
                    strokeWidth={1.5}
                  />
                  {/* Whisker caps */}
                  <line
                    x1={xWL}
                    x2={xWL}
                    y1={cy - bh * 0.28}
                    y2={cy + bh * 0.28}
                    stroke="currentColor"
                    strokeOpacity={0.65}
                  />
                  <line
                    x1={xWH}
                    x2={xWH}
                    y1={cy - bh * 0.28}
                    y2={cy + bh * 0.28}
                    stroke="currentColor"
                    strokeOpacity={0.65}
                  />

                  {/* IQR Box */}
                  <rect
                    x={xQ1}
                    y={gy}
                    width={Math.max(2, xQ3 - xQ1)}
                    height={bh}
                    rx={3}
                    fill={SEMANTIC_TYPE_COLORS.numeric}
                    fillOpacity={hoverIdx === idx ? 0.9 : 0.65}
                    stroke={SEMANTIC_TYPE_COLORS.numeric}
                  />

                  {/* Median line */}
                  <line
                    x1={xMed}
                    x2={xMed}
                    y1={gy}
                    y2={gy + bh}
                    stroke={CHART_UI_COLORS.medianLine}
                    strokeWidth={2}
                  />

                  {/* Outliers */}
                  {g.outliers.map((oVal, oIdx) => (
                    <circle
                      key={oIdx}
                      cx={x(oVal)}
                      cy={cy}
                      r={3}
                      fill={CHART_UI_COLORS.outlierDot}
                      fillOpacity={0.85}
                    />
                  ))}
                </g>
              );
            })}
          </g>
        </svg>
      )}

      {hovered && (
        <ChartTooltip x={mousePos.x} y={mousePos.y} containerWidth={width}>
          <div className="font-semibold">{hovered.group}</div>
          <div className="mt-1 space-y-0.5 text-muted-foreground">
            <div>Q1 – Q3: {formatFullNumber(hovered.q1)} – {formatFullNumber(hovered.q3)}</div>
            <div>Trung vị: <span className="text-foreground">{formatFullNumber(hovered.median)}</span></div>
            <div>Whisker: {formatFullNumber(hovered.whiskerLow)} – {formatFullNumber(hovered.whiskerHigh)}</div>
            <div>Ngoại lệ: {hovered.totalOutliers} • Số dòng: {hovered.count}</div>
          </div>
        </ChartTooltip>
      )}
    </div>
  );
}
