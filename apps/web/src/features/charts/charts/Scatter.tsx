"use client";

import { extent, max } from "d3-array";
import { Delaunay } from "d3-delaunay";
import { scaleLinear, scaleOrdinal, scaleSequential } from "d3-scale";
import { interpolateYlGnBu } from "d3-scale-chromatic";
import { useId, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { AxisBottom, AxisLeft } from "../core/Axis";
import { formatFullNumber } from "../core/format";
import {
  CATEGORICAL_PALETTE,
  CHART_UI_COLORS,
  SEMANTIC_TYPE_COLORS,
} from "../core/theme";
import { ChartTooltip } from "../core/Tooltip";
import { useChartSize } from "../core/useChartSize";
import type { ScatterDensityBin, ScatterPayload, ScatterPoint } from "../types";

const H = 310;
const M = { top: 16, right: 20, bottom: 36, left: 54 };

export default function Scatter({ payload }: { payload: ScatterPayload }) {
  const clipId = useId().replace(/:/g, "");
  const { ref, width } = useChartSize<HTMLDivElement>();
  const { points, densityBins = [], regression } = payload.data;

  const [densityMode, setDensityMode] = useState<boolean>(
    payload.meta.sampled && densityBins.length > 0,
  );
  const [hoverPt, setHoverPt] = useState<ScatterPoint | null>(null);
  const [hoverBin, setHoverBin] = useState<ScatterDensityBin | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });

  const iw = Math.max(0, width - M.left - M.right);
  const ih = H - M.top - M.bottom;

  const groups = useMemo(() => {
    const s = new Set<string>();
    for (const p of points) {
      if (p.group) s.add(p.group);
    }
    return Array.from(s);
  }, [points]);

  const colorScale = useMemo(
    () => scaleOrdinal<string, string>(CATEGORICAL_PALETTE).domain(groups),
    [groups],
  );

  const [xMin, xMax] = useMemo(() => {
    if (points.length === 0) return [0, 1];
    const [lo, hi] = extent(points, (p) => p.x) as [number, number];
    return lo === hi ? [lo - 1, hi + 1] : [lo, hi];
  }, [points]);

  const [yMin, yMax] = useMemo(() => {
    if (points.length === 0) return [0, 1];
    const [lo, hi] = extent(points, (p) => p.y) as [number, number];
    return lo === hi ? [lo - 1, hi + 1] : [lo, hi];
  }, [points]);

  const x = useMemo(
    () => scaleLinear().domain([xMin, xMax]).nice().range([0, iw]),
    [xMin, xMax, iw],
  );
  const y = useMemo(
    () => scaleLinear().domain([yMin, yMax]).nice().range([ih, 0]),
    [yMin, yMax, ih],
  );

  // Voronoi / Delaunay index for instant nearest-point hover
  const delaunay = useMemo(() => {
    if (points.length === 0 || iw <= 0 || ih <= 0) return null;
    return Delaunay.from(
      points,
      (p) => x(p.x),
      (p) => y(p.y),
    );
  }, [points, x, y, iw, ih]);

  if (points.length === 0) return null;

  const maxBinCount = max(densityBins, (b) => b.count) ?? 1;
  const densityColor = scaleSequential(interpolateYlGnBu).domain([
    0,
    maxBinCount,
  ]);

  const xName = payload.columns[0]?.name ?? "X";
  const yName = payload.columns[1]?.name ?? "Y";

  const regSegment =
    regression && iw > 0
      ? {
          x1: x(regression.xMin),
          y1: y(regression.slope * regression.xMin + regression.intercept),
          x2: x(regression.xMax),
          y2: y(regression.slope * regression.xMax + regression.intercept),
        }
      : null;

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <div className="flex flex-wrap items-center gap-3">
          {groups.map((g) => (
            <span key={g} className="inline-flex items-center gap-1.5">
              <span
                className="inline-block size-2.5 rounded-full"
                style={{
                  backgroundColor:
                    g === "Khác" ? CHART_UI_COLORS.otherBar : colorScale(g),
                }}
              />
              <span className="text-muted-foreground">{g}</span>
            </span>
          ))}
          {regression && (
            <span className="inline-flex items-center gap-1.5 text-muted-foreground">
              <span
                className="inline-block w-3.5 border-t-2 border-dashed"
                style={{ borderColor: CHART_UI_COLORS.regressionLine }}
              />
              Hồi quy OLS
            </span>
          )}
        </div>

        {densityBins.length > 0 && (
          <Button
            variant={densityMode ? "default" : "outline"}
            size="xs"
            onClick={() => {
              setDensityMode((v) => !v);
              setHoverPt(null);
              setHoverBin(null);
            }}
          >
            {densityMode ? "Xem Điểm (Delaunay)" : "Xem Lưới mật độ 2D"}
          </Button>
        )}
      </div>

      <div ref={ref} className="relative w-full" style={{ height: H }}>
        {width > 0 && (
          <svg
            width={width}
            height={H}
            role="img"
            aria-label={`Biểu đồ phân tán ${payload.title}`}
            onMouseMove={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              const mx = e.clientX - rect.left;
              const my = e.clientY - rect.top;
              setMousePos({ x: mx, y: my });

              if (densityMode) return;

              const ix = mx - M.left;
              const iy = my - M.top;
              if (!delaunay || ix < 0 || ix > iw || iy < 0 || iy > ih) {
                setHoverPt(null);
                return;
              }
              const idx = delaunay.find(ix, iy);
              const candidate = points[idx];
              if (!candidate) {
                setHoverPt(null);
                return;
              }
              const dist = Math.hypot(x(candidate.x) - ix, y(candidate.y) - iy);
              setHoverPt(dist <= 42 ? candidate : null);
            }}
            onMouseLeave={() => {
              setHoverPt(null);
              setHoverBin(null);
            }}
          >
            <g transform={`translate(${M.left},${M.top})`}>
              <defs>
                <clipPath id={clipId}>
                  <rect x={0} y={0} width={iw} height={ih} />
                </clipPath>
              </defs>
              <AxisLeft scale={y} innerWidth={iw} />
              <g transform={`translate(0,${ih})`}>
                <AxisBottom
                  scale={x}
                  tickCount={Math.max(3, Math.floor(iw / 85))}
                />
              </g>

              <g clipPath={`url(#${clipId})`}>
                {densityMode
                  ? densityBins.map((b, i) => {
                      const rx = x(b.x0);
                      const ry = y(b.y1);
                      const rw = Math.max(2, x(b.x1) - x(b.x0) - 1);
                      const rh = Math.max(2, y(b.y0) - y(b.y1) - 1);
                      return (
                        <rect
                          key={i}
                          x={rx}
                          y={ry}
                          width={rw}
                          height={rh}
                          rx={2}
                          fill={densityColor(b.count)}
                          fillOpacity={hoverBin === b ? 1 : 0.88}
                          onMouseEnter={() => setHoverBin(b)}
                          onMouseLeave={() => setHoverBin(null)}
                        />
                      );
                    })
                  : points.map((p, i) => {
                      const fill = p.group
                        ? p.group === "Khác"
                          ? CHART_UI_COLORS.otherBar
                          : colorScale(p.group)
                        : SEMANTIC_TYPE_COLORS.numeric;
                      const isHovered = hoverPt === p;
                      return (
                        <circle
                          key={i}
                          cx={x(p.x)}
                          cy={y(p.y)}
                          r={isHovered ? 5.5 : 3.4}
                          fill={fill}
                          fillOpacity={isHovered ? 1 : 0.72}
                          stroke={isHovered ? "#ffffff" : "none"}
                          strokeWidth={isHovered ? 1.5 : 0}
                        />
                      );
                    })}

                {/* OLS Linear Regression Trendline clipped cleanly to plot bounds */}
                {regSegment &&
                  Number.isFinite(regSegment.y1) &&
                  Number.isFinite(regSegment.y2) && (
                    <line
                      x1={regSegment.x1}
                      y1={regSegment.y1}
                      x2={regSegment.x2}
                      y2={regSegment.y2}
                      stroke={CHART_UI_COLORS.regressionLine}
                      strokeWidth={2}
                      strokeDasharray="6 4"
                      pointerEvents="none"
                    />
                  )}
              </g>
            </g>
          </svg>
        )}

        {hoverPt && !densityMode && (
          <ChartTooltip x={mousePos.x} y={mousePos.y} containerWidth={width}>
            {hoverPt.group && (
              <div className="mb-0.5 font-semibold">{hoverPt.group}</div>
            )}
            <div className="text-muted-foreground">
              {xName}:{" "}
              <span className="font-medium text-foreground">
                {formatFullNumber(hoverPt.x)}
              </span>
            </div>
            <div className="text-muted-foreground">
              {yName}:{" "}
              <span className="font-medium text-foreground">
                {formatFullNumber(hoverPt.y)}
              </span>
            </div>
          </ChartTooltip>
        )}

        {hoverBin && densityMode && (
          <ChartTooltip x={mousePos.x} y={mousePos.y} containerWidth={width}>
            <div className="font-semibold">Ô mật độ</div>
            <div className="text-muted-foreground">
              {xName}: [{formatFullNumber(hoverBin.x0)} –{" "}
              {formatFullNumber(hoverBin.x1)}]
            </div>
            <div className="text-muted-foreground">
              {yName}: [{formatFullNumber(hoverBin.y0)} –{" "}
              {formatFullNumber(hoverBin.y1)}]
            </div>
            <div className="mt-0.5">
              Số điểm:{" "}
              <span className="font-semibold">
                {formatFullNumber(hoverBin.count)}
              </span>
            </div>
          </ChartTooltip>
        )}
      </div>
    </div>
  );
}
