import type { ScaleBand, ScaleContinuousNumeric, ScaleTime } from "d3-scale";
import { formatCompactNumber, truncateLabel } from "./format";

type NumericOrTimeScale =
  | ScaleContinuousNumeric<number, number>
  | ScaleTime<number, number>;

export function AxisBottom({
  scale,
  tickCount = 6,
  formatTick,
}: {
  scale: NumericOrTimeScale;
  tickCount?: number;
  formatTick?: (val: number | Date) => string;
}) {
  const ticks = scale.ticks(tickCount);
  const [r0, r1] = scale.range();

  return (
    <g className="text-muted-foreground select-none" fontSize={11}>
      <line x1={r0} x2={r1} y1={0} y2={0} stroke="currentColor" strokeOpacity={0.25} />
      {ticks.map((t, idx) => {
        const x = scale(t as never);
        const label = formatTick
          ? formatTick(t)
          : t instanceof Date
            ? t.toLocaleDateString("vi-VN")
            : formatCompactNumber(Number(t));
        return (
          <g key={idx} transform={`translate(${x}, 0)`}>
            <line y2={5} stroke="currentColor" strokeOpacity={0.35} />
            <text
              y={18}
              textAnchor="middle"
              fill="currentColor"
              fillOpacity={0.8}
            >
              {label}
            </text>
          </g>
        );
      })}
    </g>
  );
}

export function AxisLeft({
  scale,
  innerWidth = 0,
  tickCount = 5,
  formatTick,
}: {
  scale: NumericOrTimeScale;
  innerWidth?: number;
  tickCount?: number;
  formatTick?: (val: number | Date) => string;
}) {
  const ticks = scale.ticks(tickCount);

  return (
    <g className="text-muted-foreground select-none" fontSize={11}>
      {ticks.map((t, idx) => {
        const y = scale(t as never);
        const label = formatTick
          ? formatTick(t)
          : formatCompactNumber(Number(t));
        return (
          <g key={idx} transform={`translate(0, ${y})`}>
            {innerWidth > 0 && (
              <line
                x1={0}
                x2={innerWidth}
                stroke="currentColor"
                strokeOpacity={0.1}
                strokeDasharray="3 3"
              />
            )}
            <text
              x={-8}
              dy="0.32em"
              textAnchor="end"
              fill="currentColor"
              fillOpacity={0.8}
            >
              {label}
            </text>
          </g>
        );
      })}
    </g>
  );
}

export function AxisLeftBand({
  scale,
  maxChars = 18,
}: {
  scale: ScaleBand<string>;
  maxChars?: number;
}) {
  const domain = scale.domain();
  const bw = scale.bandwidth();

  return (
    <g className="text-muted-foreground select-none" fontSize={11}>
      {domain.map((item) => {
        const y = (scale(item) ?? 0) + bw / 2;
        return (
          <text
            key={item}
            x={-8}
            y={y}
            dy="0.32em"
            textAnchor="end"
            fill="currentColor"
            fillOpacity={0.9}
          >
            {truncateLabel(item, maxChars)}
          </text>
        );
      })}
    </g>
  );
}
