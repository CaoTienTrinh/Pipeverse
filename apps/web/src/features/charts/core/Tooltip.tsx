import type { ReactNode } from "react";

export function ChartTooltip({
  x,
  y,
  containerWidth,
  children,
}: {
  x: number;
  y: number;
  containerWidth: number;
  children: ReactNode;
}) {
  const flipLeft = containerWidth > 0 && x > containerWidth * 0.62;

  return (
    <div
      className="pointer-events-none absolute z-30 max-w-64 rounded-lg border border-border bg-popover/95 px-3 py-2 text-xs text-popover-foreground shadow-lg backdrop-blur"
      style={{
        top: Math.max(8, y - 12),
        left: flipLeft ? undefined : Math.min(containerWidth - 16, x + 14),
        right: flipLeft ? Math.max(8, containerWidth - x + 14) : undefined,
      }}
    >
      {children}
    </div>
  );
}
