"use client";

import { max } from "d3-array";
import { scaleLinear } from "d3-scale";
import { curveMonotoneX, line } from "d3-shape";
import { memo } from "react";
import { SEMANTIC_TYPE_COLORS } from "../core/theme";
import type { ColumnSemanticType, ColumnSparkline } from "../types";

const W = 96;
const H = 26;

function SparklineInner({
  sparkline,
  semanticType,
}: {
  sparkline?: ColumnSparkline | null;
  semanticType: ColumnSemanticType;
}) {
  if (!sparkline) {
    return <span className="text-xs text-muted-foreground">—</span>;
  }

  const color = SEMANTIC_TYPE_COLORS[semanticType] ?? "#38bdf8";

  if (sparkline.kind === "histogram") {
    const counts = sparkline.counts;
    if (counts.length === 0) return <span className="text-xs text-muted-foreground">—</span>;
    const maxVal = max(counts) ?? 1;
    const bw = W / counts.length;

    return (
      <svg width={W} height={H} aria-hidden="true" className="overflow-visible">
        {counts.map((c, i) => {
          const bh = maxVal > 0 ? Math.max(c > 0 ? 2 : 0, (c / maxVal) * (H - 2)) : 0;
          return (
            <rect
              key={i}
              x={i * bw + 0.5}
              y={H - bh}
              width={Math.max(1, bw - 1)}
              height={bh}
              rx={1}
              fill={color}
              fillOpacity={0.85}
            />
          );
        })}
      </svg>
    );
  }

  if (sparkline.kind === "bar") {
    const bars = sparkline.bars.slice(0, 5);
    if (bars.length === 0) return <span className="text-xs text-muted-foreground">—</span>;
    const maxCnt = max(bars, (b) => b.count) ?? 1;
    const rowH = Math.max(3, Math.floor((H - (bars.length - 1) * 1.5) / bars.length));

    return (
      <svg width={W} height={H} aria-hidden="true">
        {bars.map((b, i) => {
          const bw = maxCnt > 0 ? Math.max(2, (b.count / maxCnt) * W) : 0;
          return (
            <rect
              key={i}
              x={0}
              y={i * (rowH + 1.5)}
              width={bw}
              height={rowH}
              rx={1.5}
              fill={color}
              fillOpacity={0.85 - i * 0.1}
            />
          );
        })}
      </svg>
    );
  }

  const pts = sparkline.points;
  if (pts.length === 0) return <span className="text-xs text-muted-foreground">—</span>;
  const x = scaleLinear()
    .domain([0, Math.max(1, pts.length - 1)])
    .range([1, W - 1]);
  const y = scaleLinear()
    .domain([0, max(pts) ?? 1])
    .range([H - 2, 2]);

  const pathGen = line<number>()
    .x((_, idx) => x(idx))
    .y((v) => y(v))
    .curve(curveMonotoneX);

  return (
    <svg width={W} height={H} aria-hidden="true">
      <path
        d={pathGen(pts) ?? ""}
        fill="none"
        stroke={color}
        strokeWidth={1.75}
      />
    </svg>
  );
}

export const Sparkline = memo(SparklineInner);
