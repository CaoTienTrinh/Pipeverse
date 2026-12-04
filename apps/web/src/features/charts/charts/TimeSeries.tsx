"use client";

import { bisector, extent, max } from "d3-array";
import { brushX } from "d3-brush";
import { scaleLinear, scaleTime } from "d3-scale";
import { select } from "d3-selection";
import { area, curveMonotoneX, line } from "d3-shape";
import { RotateCcw } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { AxisBottom, AxisLeft } from "../core/Axis";
import { formatDateByInterval, formatFullNumber } from "../core/format";
import { SEMANTIC_TYPE_COLORS } from "../core/theme";
import { ChartTooltip } from "../core/Tooltip";
import { useChartSize } from "../core/useChartSize";
import type { TimeSeriesPayload } from "../types";

const H = 290;
const M = { top: 14, right: 20, bottom: 32, left: 52 };

interface ParsedPoint {
  date: Date;
  rawT: string;
  value: number | null;
}

const bisectDate = bisector<ParsedPoint, Date>((d) => d.date).center;

export default function TimeSeries({
  payload,
}: {
  payload: TimeSeriesPayload;
}) {
  const clipId = useId().replace(/:/g, "");
  const { ref, width } = useChartSize<HTMLDivElement>();
  const brushGroupRef = useRef<SVGGElement>(null);

  const [hoverPt, setHoverPt] = useState<ParsedPoint | null>(null);
  const [mousePos, setMousePos] = useState({ x: 0, y: 0 });
  const [zoomState, setZoomState] = useState<{
    payload: TimeSeriesPayload;
    domain: [Date, Date];
  } | null>(null);

  const zoomDomain = zoomState?.payload === payload ? zoomState.domain : null;

  const parsed = useMemo<ParsedPoint[]>(
    () =>
      payload.data.points
        .map((p) => ({
          date: new Date(p.t),
          rawT: p.t,
          value: p.value,
        }))
        .filter((p) => !Number.isNaN(p.date.getTime())),
    [payload.data.points],
  );

  const iw = Math.max(0, width - M.left - M.right);
  const ih = H - M.top - M.bottom;

  const fullDomain = useMemo<[Date, Date] | null>(() => {
    if (parsed.length === 0) return null;
    return extent(parsed, (d) => d.date) as [Date, Date];
  }, [parsed]);

  const activeDomain = zoomDomain ?? fullDomain;

  // Include surrounding boundary points so zoomed curve intersects left/right plot edges cleanly inside clipPath
  const visiblePoints = useMemo(() => {
    if (!activeDomain) return [];
    const [d0, d1] = activeDomain;
    return parsed.filter((p) => p.date >= d0 && p.date <= d1);
  }, [parsed, activeDomain]);

  const renderPoints = useMemo(() => {
    if (!activeDomain || parsed.length === 0) return [];
    if (!zoomDomain) return parsed;
    const [d0, d1] = activeDomain;
    let firstIdx = parsed.findIndex((p) => p.date >= d0);
    let lastIdx = parsed.findLastIndex((p) => p.date <= d1);
    if (firstIdx === -1) firstIdx = parsed.length - 1;
    if (lastIdx === -1) lastIdx = 0;
    const from = Math.max(0, firstIdx - 1);
    const to = Math.min(parsed.length - 1, lastIdx + 1);
    return from <= to ? parsed.slice(from, to + 1) : [];
  }, [parsed, activeDomain, zoomDomain]);

  const x = useMemo(() => {
    const dom = activeDomain ?? [new Date(), new Date()];
    return scaleTime().domain(dom).range([0, iw]);
  }, [activeDomain, iw]);

  // Attach d3-brush for horizontal semantic time zoom
  useEffect(() => {
    const gEl = brushGroupRef.current;
    if (!gEl || iw <= 20 || ih <= 20 || parsed.length < 2) return;

    const brushBehavior = brushX<unknown>()
      .extent([
        [0, 0],
        [iw, ih],
      ])
      .on("end", (event) => {
        if (!event.selection) return;
        const [px0, px1] = event.selection as [number, number];
        select(gEl).call(brushBehavior.move, null);
        if (Math.abs(px1 - px0) < 8) return;
        const nextStart = x.invert(px0);
        const nextEnd = x.invert(px1);
        if (nextEnd > nextStart) {
          setZoomState({ payload, domain: [nextStart, nextEnd] });
          setHoverPt(null);
        }
      });

    const sel = select(gEl);
    sel.call(brushBehavior);
    return () => {
      sel.on(".brush", null);
    };
  }, [iw, ih, parsed.length, x, payload]);

  if (parsed.length === 0 || !activeDomain) return null;

  const hoverCandidates = visiblePoints.length > 0 ? visiblePoints : renderPoints;
  const yMax = max(hoverCandidates, (d) => d.value ?? 0) ?? 1;
  const y = scaleLinear()
    .domain([0, yMax > 0 ? yMax : 1])
    .nice()
    .range([ih, 0]);

  const lineGen = line<ParsedPoint>()
    .defined((d) => d.value !== null && Number.isFinite(d.value))
    .x((d) => x(d.date))
    .y((d) => y(d.value ?? 0))
    .curve(curveMonotoneX);

  const areaGen = area<ParsedPoint>()
    .defined((d) => d.value !== null && Number.isFinite(d.value))
    .x((d) => x(d.date))
    .y0(ih)
    .y1((d) => y(d.value ?? 0))
    .curve(curveMonotoneX);

  const color = SEMANTIC_TYPE_COLORS.datetime;

  return (
    <div className="space-y-2">
      {zoomDomain && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs">
          <span>
            Đang phóng to:{" "}
            <strong>
              {formatDateByInterval(zoomDomain[0], payload.data.interval)}
            </strong>{" "}
            →{" "}
            <strong>
              {formatDateByInterval(zoomDomain[1], payload.data.interval)}
            </strong>{" "}
            ({visiblePoints.length} mốc)
          </span>
          <Button
            variant="outline"
            size="xs"
            onClick={() => setZoomState(null)}
          >
            <RotateCcw className="size-3" />
            Đặt lại Zoom
          </Button>
        </div>
      )}

      <div ref={ref} className="relative w-full" style={{ height: H }}>
        {width > 0 && (
          <svg
            width={width}
            height={H}
            role="img"
            aria-label={`Chuỗi thời gian ${payload.title}`}
            onMouseMove={(e) => {
              const rect = e.currentTarget.getBoundingClientRect();
              const mx = e.clientX - rect.left;
              const my = e.clientY - rect.top;
              setMousePos({ x: mx, y: my });
              const innerX = mx - M.left;
              if (innerX < 0 || innerX > iw || hoverCandidates.length === 0) {
                setHoverPt(null);
                return;
              }
              const hoveredDate = x.invert(innerX);
              const idx = bisectDate(hoverCandidates, hoveredDate);
              setHoverPt(hoverCandidates[idx] ?? null);
            }}
            onMouseLeave={() => setHoverPt(null)}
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
                  tickCount={Math.max(3, Math.floor(iw / 110))}
                  formatTick={(val) =>
                    val instanceof Date
                      ? formatDateByInterval(val, payload.data.interval)
                      : String(val)
                  }
                />
              </g>

              <g clipPath={`url(#${clipId})`}>
                <path
                  d={areaGen(renderPoints) ?? ""}
                  fill={color}
                  fillOpacity={0.14}
                />
                <path
                  d={lineGen(renderPoints) ?? ""}
                  fill="none"
                  stroke={color}
                  strokeWidth={2}
                />

                {hoverCandidates.length === 1 &&
                  hoverCandidates[0].value !== null && (
                    <circle
                      cx={x(hoverCandidates[0].date)}
                      cy={y(hoverCandidates[0].value)}
                      r={4}
                      fill={color}
                    />
                  )}
              </g>

              {/* Crosshair & active point */}
              {hoverPt && (
                <g pointerEvents="none" clipPath={`url(#${clipId})`}>
                  <line
                    x1={x(hoverPt.date)}
                    x2={x(hoverPt.date)}
                    y1={0}
                    y2={ih}
                    stroke="currentColor"
                    strokeOpacity={0.35}
                    strokeDasharray="3 3"
                  />
                  {hoverPt.value !== null && (
                    <circle
                      cx={x(hoverPt.date)}
                      cy={y(hoverPt.value)}
                      r={4}
                      fill={color}
                      stroke="#09090b"
                      strokeWidth={1.5}
                    />
                  )}
                </g>
              )}

              {/* Interactive D3 Brush Layer */}
              <g
                ref={brushGroupRef}
                data-export-ignore="true"
                className="cursor-crosshair"
              />
            </g>
          </svg>
        )}

        {hoverPt && (
          <ChartTooltip x={mousePos.x} y={mousePos.y} containerWidth={width}>
            <div className="font-semibold">
              {formatDateByInterval(hoverPt.date, payload.data.interval)}
            </div>
            <div className="mt-0.5 text-muted-foreground">
              {payload.stats.metric === "sum" ? "Tổng: " : "Số bản ghi: "}
              <span className="font-medium text-foreground">
                {hoverPt.value !== null
                  ? formatFullNumber(hoverPt.value)
                  : "Trống (gap)"}
              </span>
            </div>
          </ChartTooltip>
        )}
      </div>
    </div>
  );
}
