"use client";

import { scaleOrdinal } from "d3-scale";
import { arc, pie, type PieArcDatum } from "d3-shape";
import { useMemo, useState } from "react";
import {
  formatCompactNumber,
  formatFullNumber,
  formatRatioPercent,
  truncateLabel,
} from "../core/format";
import { CATEGORICAL_PALETTE, CHART_UI_COLORS } from "../core/theme";
import { ChartTooltip } from "../core/Tooltip";
import { useChartSize } from "../core/useChartSize";
import type { DonutPayload, DonutSlice } from "../types";

const SVG_SIZE = 220;

export default function Donut({ payload }: { payload: DonutPayload }) {
  const { ref, width } = useChartSize<HTMLDivElement>();
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  const { slices } = payload.data;
  const colorScale = useMemo(
    () =>
      scaleOrdinal<string, string>(CATEGORICAL_PALETTE).domain(
        slices.map((s) => s.label),
      ),
    [slices],
  );

  const arcs = useMemo(() => {
    const pieGen = pie<DonutSlice>()
      .value((d) => d.value)
      .sort(null)
      .padAngle(0.02);
    return pieGen(slices);
  }, [slices]);

  if (slices.length === 0) return null;

  const radius = SVG_SIZE / 2 - 14;
  const innerR = radius * 0.6;

  const arcNormal = arc<PieArcDatum<DonutSlice>>()
    .innerRadius(innerR)
    .outerRadius(radius)
    .cornerRadius(4);

  const arcHover = arc<PieArcDatum<DonutSlice>>()
    .innerRadius(innerR)
    .outerRadius(radius + 6)
    .cornerRadius(4);

  const activeSlice = hoverIdx !== null ? slices[hoverIdx] : null;

  return (
    <div
      ref={ref}
      className="relative grid grid-cols-1 items-center gap-4 sm:grid-cols-[220px_1fr]"
      style={{ minHeight: SVG_SIZE }}
    >
      {width > 0 && (
        <>
          <div className="flex justify-center">
            <svg
              width={SVG_SIZE}
              height={SVG_SIZE}
              role="img"
              aria-label={`Biểu đồ Donut ${payload.title}`}
              onMouseMove={(e) => {
                const containerRect = ref.current?.getBoundingClientRect();
                if (!containerRect) return;
                setMousePos({
                  x: e.clientX - containerRect.left,
                  y: e.clientY - containerRect.top,
                });
              }}
            >
              <g transform={`translate(${SVG_SIZE / 2},${SVG_SIZE / 2})`}>
                {arcs.map((a, idx) => {
                  const fill = a.data.isOther
                    ? CHART_UI_COLORS.otherBar
                    : colorScale(a.data.label);
                  const isHovered = hoverIdx === idx;
                  return (
                    <path
                      key={a.data.label}
                      d={(isHovered ? arcHover(a) : arcNormal(a)) ?? ""}
                      fill={fill}
                      fillOpacity={hoverIdx === null || isHovered ? 0.92 : 0.45}
                      className="cursor-pointer transition-opacity"
                      onMouseEnter={() => setHoverIdx(idx)}
                      onMouseLeave={() => setHoverIdx(null)}
                    />
                  );
                })}

                {/* Center Callout */}
                <text
                  y={-5}
                  textAnchor="middle"
                  fontSize={17}
                  fontWeight={700}
                  fill="currentColor"
                >
                  {activeSlice
                    ? formatRatioPercent(activeSlice.ratio)
                    : formatCompactNumber(payload.stats.totalValue)}
                </text>
                <text
                  y={15}
                  textAnchor="middle"
                  fontSize={11}
                  fill="currentColor"
                  fillOpacity={0.65}
                >
                  {activeSlice
                    ? truncateLabel(activeSlice.label, 14)
                    : payload.stats.metric === "sum"
                      ? "Tổng giá trị"
                      : "Tổng bản ghi"}
                </text>
              </g>
            </svg>
          </div>

          {/* Interactive Legend */}
          <div className="min-w-0 space-y-1.5 text-xs">
            {slices.map((s, idx) => {
              const fill = s.isOther
                ? CHART_UI_COLORS.otherBar
                : colorScale(s.label);
              return (
                <div
                  key={s.label}
                  onMouseEnter={() => setHoverIdx(idx)}
                  onMouseLeave={() => setHoverIdx(null)}
                  className={`flex items-center justify-between gap-2 rounded-md px-2.5 py-1 transition-colors ${
                    hoverIdx === idx ? "bg-muted/70" : "bg-muted/20"
                  }`}
                >
                  <span className="flex min-w-0 items-center gap-2">
                    <span
                      className="size-2.5 shrink-0 rounded-sm"
                      style={{ backgroundColor: fill }}
                    />
                    <span className="truncate">{s.label}</span>
                  </span>
                  <span className="shrink-0 font-medium tabular-nums">
                    {formatRatioPercent(s.ratio)}
                  </span>
                </div>
              );
            })}
          </div>
        </>
      )}

      {activeSlice && (
        <ChartTooltip x={mousePos.x} y={mousePos.y} containerWidth={width}>
          <div className="font-semibold">{activeSlice.label}</div>
          <div className="mt-0.5 text-muted-foreground">
            Giá trị:{" "}
            <span className="font-medium text-foreground">
              {formatFullNumber(activeSlice.value)}
            </span>{" "}
            ({formatRatioPercent(activeSlice.ratio)})
          </div>
        </ChartTooltip>
      )}
    </div>
  );
}
