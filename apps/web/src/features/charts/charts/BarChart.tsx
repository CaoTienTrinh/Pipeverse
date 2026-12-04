"use client";

import { max } from "d3-array";
import { scaleBand, scaleLinear } from "d3-scale";
import { useState } from "react";
import { AxisBottom, AxisLeftBand } from "../core/Axis";
import { formatFullNumber, formatRatioPercent } from "../core/format";
import { CHART_UI_COLORS, SEMANTIC_TYPE_COLORS } from "../core/theme";
import { ChartTooltip } from "../core/Tooltip";
import { useChartSize } from "../core/useChartSize";
import type { BarChartPayload } from "../types";

export default function BarChart({ payload }: { payload: BarChartPayload }) {
  const { ref, width } = useChartSize<HTMLDivElement>();
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  const { items } = payload.data;
  if (items.length === 0) return null;

  const leftM =
    width > 0 ? Math.min(132, Math.max(84, Math.floor(width * 0.27))) : 120;
  const M = { top: 10, right: 20, bottom: 30, left: leftM };
  const H = Math.max(180, items.length * 34 + M.top + M.bottom);
  const iw = Math.max(0, width - M.left - M.right);
  const ih = H - M.top - M.bottom;

  const xMax = max(items, (d) => d.count) ?? 1;
  const x = scaleLinear().domain([0, xMax]).nice().range([0, iw]);
  const y = scaleBand<string>()
    .domain(items.map((d) => d.label))
    .range([0, ih])
    .padding(0.26);

  const baseColor =
    SEMANTIC_TYPE_COLORS[payload.columns[0]?.kind ?? "categorical"];
  const hovered = hoverIdx !== null ? items[hoverIdx] : null;

  return (
    <div ref={ref} className="relative w-full" style={{ height: H }}>
      {width > 0 && (
        <svg
          width={width}
          height={H}
          role="img"
          aria-label={`Biểu đồ thanh ${payload.title}`}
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

            {items.map((it, idx) => {
              const by = y(it.label) ?? 0;
              const bh = y.bandwidth();
              const bw = Math.max(2, x(it.count));
              const fill = it.isOther ? CHART_UI_COLORS.otherBar : baseColor;

              return (
                <rect
                  key={`${it.label}-${idx}`}
                  x={0}
                  y={by}
                  width={bw}
                  height={bh}
                  rx={3}
                  fill={fill}
                  fillOpacity={hoverIdx === idx ? 1 : 0.8}
                  onMouseEnter={() => setHoverIdx(idx)}
                  onMouseLeave={() => setHoverIdx(null)}
                />
              );
            })}
          </g>
        </svg>
      )}

      {hovered && (
        <ChartTooltip x={mousePos.x} y={mousePos.y} containerWidth={width}>
          <div className="font-semibold break-words">{hovered.label}</div>
          <div className="mt-0.5 text-muted-foreground">
            {payload.columns.some((c) => c.kind === "numeric")
              ? "Giá trị: "
              : "Số lượng: "}
            <span className="font-medium text-foreground">
              {formatFullNumber(hovered.count)}
            </span>{" "}
            ({formatRatioPercent(hovered.ratio)})
          </div>
        </ChartTooltip>
      )}
    </div>
  );
}
