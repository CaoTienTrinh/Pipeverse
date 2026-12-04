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

const H = 260;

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

  const isCompact = width < 440;
  const ringAreaW = isCompact ? width : Math.floor(width * 0.52);
  const radius = Math.max(54, Math.min(ringAreaW / 2 - 14, H / 2 - 14));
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
  const centerX = isCompact ? width / 2 : ringAreaW / 2;
  const centerY = H / 2;

  return (
    <div
      ref={ref}
      className="relative flex flex-wrap items-center gap-4"
      style={{ minHeight: H }}
    >
      {width > 0 && (
        <>
          <svg
            width={isCompact ? width : ringAreaW}
            height={H}
            role="img"
            aria-label={`Biểu đồ Donut ${payload.title}`}
            onMouseMove={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              setMousePos({
                x: e.clientX - rect.left,
                y: e.clientY - rect.top,
              });
            }}
          >
            <g transform={`translate(${centerX},${centerY})`}>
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
                    fillOpacity={
                      hoverIdx === null || isHovered ? 0.92 : 0.45
                    }
                    className="transition-opacity cursor-pointer"
                    onMouseEnter={() => setHoverIdx(idx)}
                    onMouseLeave={() => setHoverIdx(null)}
                  />
                );
              })}

              {/* Center Callout */}
              <text
                y={-5}
                textAnchor="middle"
                fontSize={18}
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

          {/* Interactive Legend */}
          <div className="flex-1 min-w-[180px] space-y-1.5 text-xs">
            {slices.map((s, idx) => {
              const fill = s.isOther
                ? CHART_UI_COLORS.otherBar
                : colorScale(s.label);
              return (
                <div
                  key={s.label}
                  onMouseEnter={() => setHoverIdx(idx)}
                  onMouseLeave={() => setHoverIdx(null)}
                  className={`flex items-center justify-between gap-2 rounded-md px-2 py-1 transition-colors ${
                    hoverIdx === idx ? "bg-muted/60" : ""
                  }`}
                >
                  <span className="flex items-center gap-2 truncate">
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
