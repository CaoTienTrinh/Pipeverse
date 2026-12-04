import { timeFormat } from "d3-time-format";

const viCompact = new Intl.NumberFormat("vi-VN", {
  notation: "compact",
  maximumFractionDigits: 1,
});

const viNumber = new Intl.NumberFormat("vi-VN", {
  maximumFractionDigits: 2,
});

const viPercent = new Intl.NumberFormat("vi-VN", {
  style: "percent",
  maximumFractionDigits: 1,
});

const fmtDay = timeFormat("%d/%m/%Y");
const fmtHour = timeFormat("%d/%m %H:%M");
const fmtMonth = timeFormat("%m/%Y");

export function formatCompactNumber(val: number): string {
  if (!Number.isFinite(val)) return "—";
  if (Math.abs(val) < 1000) return viNumber.format(val);
  return viCompact.format(val);
}

export function formatFullNumber(val: number): string {
  if (!Number.isFinite(val)) return "—";
  return viNumber.format(val);
}

export function formatRatioPercent(ratio: number): string {
  if (!Number.isFinite(ratio)) return "—";
  return viPercent.format(ratio);
}

export function formatDateByInterval(date: Date, interval = "day"): string {
  if (Number.isNaN(date.getTime())) return "—";
  if (interval === "hour") return fmtHour(date);
  if (interval === "month") return fmtMonth(date);
  return fmtDay(date);
}

export function truncateLabel(label: string, maxChars = 20): string {
  if (label.length <= maxChars) return label;
  return `${label.slice(0, maxChars - 1)}…`;
}
