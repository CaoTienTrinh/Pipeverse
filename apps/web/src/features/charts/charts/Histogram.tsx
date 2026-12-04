"use client";

import { max } from "d3-array";
import { scaleLinear, scaleSymlog } from "d3-scale";
import { useState } from "react";
import { AxisBottom, AxisLeft } from "../core/Axis";
import { formatFullNumber } from "../core/format";
import { CHART_UI_COLORS, SEMANTIC_TYPE_COLORS } from "../core/theme";
import { ChartTooltip } from "../core/Tooltip";
import { useChartSize } from "../core/useChartSize";
import type { HistogramPayload } from "../types";

const H = 280;
const M = { top: 14, right: 16, bottom: 32, left: 48 };

export default function Histogram({
  payload,
  useLogScale = false,
}: {
  payload: HistogramPayload;
  useLogScale?: boolean;
}) {
  const { ref, width } = useChartSize<HTMLDivElement>();
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  const { bins } = payload.data;
  if (bins.length === 0) return null;

  const iw = Math.max(0, width - M.left - M.right);
  const ih = H - M.top - M.bottom;

  const xMin = bins[0].x0;
  const xMax = bins[bins.length - 1].x1;
  const yMax = max(bins, (b) => b.count) ?? 1;

  const x = scaleLinear().domain([xMin, xMax]).range([0, iw]);
  const y = useLogScale
    ? scaleSymlog().constant(1).domain([0, yMax]).range([ih, 0])
    : scaleLinear().domain([0, yMax]).nice().range([ih, 0]);

  const hoveredBin = hoverIdx !== null ? bins[hoverIdx] : null;
  const medianX = x(payload.stats.median);
  const meanX = x(payload.stats.mean);

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-4 text-[11px] text-muted-foreground">
        <span className="inline-flex items-center gap-1.5">
          <span
            className="inline-block w-3.5 border-t-2 border-dashed"
            style={{ borderColor: CHART_UI_COLORS.medianLine }}
          />
          Trung vị ({formatFullNumber(payload.stats.median)})
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span
            className="inline-block w-3.5 border-t-2 border-dotted"
            style={{ borderColor: CHART_UI_COLORS.meanLine }}
          />
          Trung bình ({formatFullNumber(payload.stats.mean)})
        </span>
      </div>

      <div ref={ref} className="relative w-full" style={{ height: H }}>
        {width > 0 && (
          <svg
            width={width}
            height={H}
            role="img"
            aria-label={`Histogram ${payload.columns[0]?.name}, trung vị ${payload.stats.median}`}
            onMouseMove={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              setMousePos({ x: e.clientX - rect.left, y: e.clientY - rect.top });
            }}
          >
            <g transform={`translate(${M.left},${M.top})`}>
              <AxisLeft scale={y} innerWidth={iw} />
              <g transform={`translate(0,${ih})`}>
                <AxisBottom
                  scale={x}
                  tickCount={Math.max(3, Math.floor(iw / 85))}
                />
              </g>

              {bins.map((b, i) => {
                const bx = x(b.x0) + 0.5;
                const bw = Math.max(1, x(b.x1) - x(b.x0) - 1);
                const by = y(b.count);
                const bh = Math.max(0, ih - by);
                return (
                  <rect
                    key={i}
                    x={bx}
                    y={by}
                    width={bw}
                    height={bh}
                    rx={2}
                    fill={SEMANTIC_TYPE_COLORS.numeric}
                    fillOpacity={hoverIdx === i ? 1 : 0.78}
                    className="transition-opacity"
                    onMouseEnter={() => setHoverIdx(i)}
                    onMouseLeave={() => setHoverIdx(null)}
                  />
                );
              })}

              {/* Median reference line */}
              {Number.isFinite(medianX) && medianX >= 0 && medianX <= iw && (
                <line
                  x1={medianX}
                  x2={medianX}
                  y1={0}
                  y2={ih}
                  stroke={CHART_UI_COLORS.medianLine}
                  strokeWidth={1.5}
                  strokeDasharray="4 3"
                />
              )}

              {/* Mean reference line */}
              {Number.isFinite(meanX) && meanX >= 0 && meanX <= iw && (
                <line
                  x1={meanX}
                  x2={meanX}
                  y1={0}
                  y2={ih}
                  stroke={CHART_UI_COLORS.meanLine}
                  strokeWidth={1.25}
                  strokeDasharray="2 3"
                />
              )}
            </g>
          </svg>
        )}

        {hoveredBin && (
          <ChartTooltip x={mousePos.x} y={mousePos.y} containerWidth={width}>
            <div className="font-medium">
              [{formatFullNumber(hoveredBin.x0)} – {formatFullNumber(hoveredBin.x1)}]
            </div>
            <div className="mt-0.5 text-muted-foreground">
              Số lượng:{" "}
              <span className="font-semibold text-foreground">
                {formatFullNumber(hoveredBin.count)}
              </span>
            </div>
          </ChartTooltip>
        )}
      </div>
    </div>
  );
}
