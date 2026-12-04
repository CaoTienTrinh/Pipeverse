"use client";

import { scaleBand, scaleLinear } from "d3-scale";
import { useMemo, useState } from "react";
import { AxisBottom, AxisLeftBand } from "../core/Axis";
import {
  formatFullNumber,
  formatRatioPercent,
} from "../core/format";
import { CATEGORICAL_PALETTE, LIKERT_DIVERGING_COLORS } from "../core/theme";
import { ChartTooltip } from "../core/Tooltip";
import { useChartSize } from "../core/useChartSize";
import type { LikertPayload } from "../types";

interface HoverState {
  question: string;
  category: string;
  count: number;
  ratio: number;
  netAgreement: number;
}

export default function LikertBar({ payload }: { payload: LikertPayload }) {
  const { ref, width } = useChartSize<HTMLDivElement>();
  const [hover, setHover] = useState<HoverState | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  const { categories, neutralIndex, items } = payload.data;

  const catColors = useMemo(() => {
    const n = categories.length;
    if (n === 0) return [];
    const mid = neutralIndex ?? Math.floor(n / 2);
    return categories.map((_, idx) => {
      if (neutralIndex !== null && idx === neutralIndex) {
        return LIKERT_DIVERGING_COLORS.neutral;
      }
      if (idx < mid) {
        return idx === 0 && mid >= 2
          ? LIKERT_DIVERGING_COLORS.strongNegative
          : LIKERT_DIVERGING_COLORS.negative;
      }
      if (idx > mid || neutralIndex === null) {
        return idx === n - 1 && n - mid >= 2
          ? LIKERT_DIVERGING_COLORS.strongPositive
          : LIKERT_DIVERGING_COLORS.positive;
      }
      return CATEGORICAL_PALETTE[idx % CATEGORICAL_PALETTE.length];
    });
  }, [categories, neutralIndex]);

  if (items.length === 0 || categories.length === 0) return null;

  const leftM =
    width > 0 ? Math.min(126, Math.max(84, Math.floor(width * 0.25))) : 115;
  const M = { top: 12, right: 64, bottom: 32, left: leftM };
  const rowH = 38;
  const H = Math.max(180, items.length * rowH + M.top + M.bottom);
  const iw = Math.max(0, width - M.left - M.right);
  const ih = H - M.top - M.bottom;

  const yBand = scaleBand<string>()
    .domain(items.map((it) => it.question))
    .range([0, ih])
    .padding(0.28);

  const x = scaleLinear().domain([-1, 1]).range([0, iw]);
  const midIdx = neutralIndex ?? Math.floor(categories.length / 2);

  return (
    <div className="space-y-3">
      {/* Category Legend */}
      <div className="flex flex-wrap items-center gap-3 text-xs">
        {categories.map((cat, idx) => (
          <span key={cat} className="inline-flex items-center gap-1.5">
            <span
              className="inline-block size-2.5 rounded-sm"
              style={{ backgroundColor: catColors[idx] }}
            />
            <span className="text-muted-foreground">{cat}</span>
          </span>
        ))}
      </div>

      <div ref={ref} className="relative w-full" style={{ height: H }}>
        {width > 0 && (
          <svg
            width={width}
            height={H}
            role="img"
            aria-label={`Biểu đồ phân kỳ Likert ${payload.title}`}
            onMouseMove={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              setMousePos({
                x: e.clientX - rect.left,
                y: e.clientY - rect.top,
              });
            }}
          >
            <g transform={`translate(${M.left},${M.top})`}>
              <AxisLeftBand
                scale={yBand}
                maxChars={Math.max(10, Math.floor(leftM / 7.2))}
              />
              <g transform={`translate(0,${ih})`}>
                <AxisBottom
                  scale={x}
                  tickCount={Math.min(5, Math.max(3, Math.floor(iw / 85)))}
                  formatTick={(v) => `${Math.round(Math.abs(Number(v)) * 100)}%`}
                />
              </g>

              {items.map((item) => {
                const ry = yBand(item.question) ?? 0;
                const bh = yBand.bandwidth();

                const neutralRatio =
                  neutralIndex !== null
                    ? item.segments[neutralIndex]?.ratio ?? 0
                    : 0;
                let leftSum = 0;
                for (let i = 0; i < midIdx; i++) {
                  leftSum += item.segments[i]?.ratio ?? 0;
                }
                let cursor = -(leftSum + neutralRatio / 2);

                return (
                  <g key={item.question}>
                    {item.segments.map((seg, sIdx) => {
                      const start = cursor;
                      const end = cursor + seg.ratio;
                      cursor = end;
                      if (seg.ratio <= 0) return null;
                      const sx = x(start);
                      const sw = Math.max(1, x(end) - sx - 0.5);
                      return (
                        <rect
                          key={seg.category}
                          x={sx}
                          y={ry}
                          width={sw}
                          height={bh}
                          rx={2}
                          fill={catColors[sIdx]}
                          fillOpacity={
                            hover?.question === item.question &&
                            hover?.category === seg.category
                              ? 1
                              : 0.86
                          }
                          onMouseEnter={() =>
                            setHover({
                              question: item.question,
                              category: seg.category,
                              count: seg.count,
                              ratio: seg.ratio,
                              netAgreement: item.netAgreement,
                            })
                          }
                          onMouseLeave={() => setHover(null)}
                        />
                      );
                    })}

                    {/* Net Agreement Badge on Right */}
                    <text
                      x={iw + 10}
                      y={ry + bh / 2}
                      dy="0.34em"
                      fontSize={11}
                      fontWeight={600}
                      fill={
                        item.netAgreement >= 0 ? "#34d399" : "#fb7185"
                      }
                    >
                      {item.netAgreement > 0 ? "+" : ""}
                      {item.netAgreement}%
                    </text>
                  </g>
                );
              })}

              {/* Center 0% Neutral Axis Line */}
              <line
                x1={x(0)}
                x2={x(0)}
                y1={0}
                y2={ih}
                stroke="currentColor"
                strokeOpacity={0.55}
                strokeDasharray="3 3"
                pointerEvents="none"
              />
            </g>
          </svg>
        )}

        {hover && (
          <ChartTooltip x={mousePos.x} y={mousePos.y} containerWidth={width}>
            <div className="font-semibold">{hover.question}</div>
            <div className="mt-0.5 text-muted-foreground">
              Mức:{" "}
              <span className="font-medium text-foreground">
                {hover.category}
              </span>
            </div>
            <div className="text-muted-foreground">
              Số lượng:{" "}
              <span className="font-medium text-foreground">
                {formatFullNumber(hover.count)} (
                {formatRatioPercent(hover.ratio)})
              </span>
            </div>
            <div className="text-muted-foreground">
              Net Agreement:{" "}
              <span className="font-semibold text-foreground">
                {hover.netAgreement > 0 ? "+" : ""}
                {hover.netAgreement}%
              </span>
            </div>
          </ChartTooltip>
        )}
      </div>
    </div>
  );
}
