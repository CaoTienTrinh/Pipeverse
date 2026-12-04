"use client";

import {
  hierarchy,
  treemap,
  treemapSquarify,
  type HierarchyRectangularNode,
} from "d3-hierarchy";
import { scaleOrdinal } from "d3-scale";
import { useId, useMemo, useState } from "react";
import {
  formatCompactNumber,
  formatFullNumber,
  formatRatioPercent,
  truncateLabel,
} from "../core/format";
import { CATEGORICAL_PALETTE, CHART_UI_COLORS } from "../core/theme";
import { ChartTooltip } from "../core/Tooltip";
import { useChartSize } from "../core/useChartSize";
import type { TreemapNode, TreemapPayload } from "../types";

const H = 310;

export default function Treemap({ payload }: { payload: TreemapPayload }) {
  const uid = useId().replace(/:/g, "");
  const { ref, width } = useChartSize<HTMLDivElement>();
  const [hoverLeaf, setHoverLeaf] =
    useState<HierarchyRectangularNode<TreemapNode> | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  const leaves = useMemo(() => {
    if (width <= 0 || !payload.data.root.children?.length) return [];
    const rootH = hierarchy<TreemapNode>(payload.data.root)
      .sum((d) => (d.children && d.children.length > 0 ? 0 : d.value ?? 0))
      .sort((a, b) => (b.value ?? 0) - (a.value ?? 0));

    const layout = treemap<TreemapNode>()
      .tile(treemapSquarify)
      .size([width, H])
      .paddingOuter(3)
      .paddingInner(2)
      .round(true);

    return layout(rootH).leaves();
  }, [payload.data.root, width]);

  const topNames = useMemo(
    () => (payload.data.root.children ?? []).map((c) => c.name),
    [payload.data.root.children],
  );
  const colorScale = useMemo(
    () => scaleOrdinal<string, string>(CATEGORICAL_PALETTE).domain(topNames),
    [topNames],
  );

  if (!payload.data.root.children?.length) return null;

  const total = payload.stats.totalValue || 1;

  function resolveBranchName(leaf: HierarchyRectangularNode<TreemapNode>): string {
    let cur: HierarchyRectangularNode<TreemapNode> = leaf;
    while (cur.parent && cur.parent.data.name !== "root") {
      cur = cur.parent;
    }
    return cur.data.name;
  }

  return (
    <div ref={ref} className="relative w-full" style={{ height: H }}>
      {width > 0 && (
        <svg
          width={width}
          height={H}
          role="img"
          aria-label={`Treemap ${payload.title}`}
          onMouseMove={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            setMousePos({ x: e.clientX - rect.left, y: e.clientY - rect.top });
          }}
        >
          {leaves.map((leaf, i) => {
            const w = Math.max(0, leaf.x1 - leaf.x0);
            const h = Math.max(0, leaf.y1 - leaf.y0);
            const branch = resolveBranchName(leaf);
            const isOther =
              branch.startsWith("Khác") || leaf.data.name === "Khác";
            const fill = isOther
              ? CHART_UI_COLORS.otherBar
              : colorScale(branch);
            const textColor = isOther ? "#f8fafc" : "#09090b";
            const val = leaf.value ?? 0;
            const share = val / total;
            const canShowTitle = w >= 56 && h >= 26;
            const canShowValue = w >= 72 && h >= 44;
            const tileClipId = `${uid}-t-${i}`;

            return (
              <g
                key={`${branch}-${leaf.data.name}-${i}`}
                transform={`translate(${leaf.x0},${leaf.y0})`}
                onMouseEnter={() => setHoverLeaf(leaf)}
                onMouseLeave={() => setHoverLeaf(null)}
              >
                <defs>
                  <clipPath id={tileClipId}>
                    <rect width={Math.max(0, w - 4)} height={h} rx={4} />
                  </clipPath>
                </defs>
                <rect
                  width={w}
                  height={h}
                  rx={4}
                  fill={fill}
                  fillOpacity={hoverLeaf === leaf ? 0.96 : 0.8}
                  stroke={hoverLeaf === leaf ? "#ffffff" : "none"}
                  strokeWidth={hoverLeaf === leaf ? 1.5 : 0}
                />
                <g clipPath={`url(#${tileClipId})`} pointerEvents="none">
                  {canShowTitle && (
                    <text
                      x={7}
                      y={16}
                      fontSize={11}
                      fontWeight={600}
                      fill={textColor}
                    >
                      {truncateLabel(
                        leaf.parent && leaf.parent.data.name !== "root"
                          ? `${branch} / ${leaf.data.name}`
                          : leaf.data.name,
                        Math.max(5, Math.floor((w - 14) / 7.4)),
                      )}
                    </text>
                  )}
                  {canShowValue && (
                    <text
                      x={7}
                      y={32}
                      fontSize={10.5}
                      fill={textColor}
                      fillOpacity={0.85}
                    >
                      {formatCompactNumber(val)} ({formatRatioPercent(share)})
                    </text>
                  )}
                </g>
              </g>
            );
          })}
        </svg>
      )}

      {hoverLeaf && (
        <ChartTooltip x={mousePos.x} y={mousePos.y} containerWidth={width}>
          <div className="font-semibold">
            {hoverLeaf.parent && hoverLeaf.parent.data.name !== "root"
              ? `${hoverLeaf.parent.data.name} → ${hoverLeaf.data.name}`
              : hoverLeaf.data.name}
          </div>
          <div className="mt-0.5 text-muted-foreground">
            {payload.stats.metric === "sum" ? "Tổng giá trị: " : "Số dòng: "}
            <span className="font-medium text-foreground">
              {formatFullNumber(hoverLeaf.value ?? 0)}
            </span>{" "}
            ({formatRatioPercent((hoverLeaf.value ?? 0) / total)})
          </div>
        </ChartTooltip>
      )}
    </div>
  );
}
