import type { ColumnSemanticType } from "../types";

/**
 * Color-blind-safe palette (Okabe-Ito inspired) tuned for dark & light surfaces.
 */
export const SEMANTIC_TYPE_COLORS: Record<ColumnSemanticType, string> = {
  numeric: "#38bdf8", // sky-400
  categorical: "#a78bfa", // violet-400
  ordinal: "#f59e0b", // amber-500
  datetime: "#34d399", // emerald-400
  boolean: "#2dd4bf", // teal-400
  geo: "#fb7185", // rose-400
  text: "#94a3b8", // slate-400
  id: "#64748b", // slate-500
};

export const CATEGORICAL_PALETTE: readonly string[] = [
  "#38bdf8", // sky
  "#a78bfa", // violet
  "#34d399", // emerald
  "#f59e0b", // amber
  "#fb7185", // rose
  "#2dd4bf", // teal
  "#f472b6", // pink
  "#818cf8", // indigo
  "#a3e635", // lime
  "#94a3b8", // slate
];

export const LIKERT_DIVERGING_COLORS = {
  strongNegative: "#f43f5e", // rose-500
  negative: "#fb923c", // orange-400
  neutral: "#64748b", // slate-500
  positive: "#2dd4bf", // teal-400
  strongPositive: "#10b981", // emerald-500
} as const;

export const CHART_UI_COLORS = {
  otherBar: "#475569", // muted slate for "Khác" (isOther)
  medianLine: "#fbbf24", // amber-400 reference line
  meanLine: "#f472b6", // pink-400 reference line
  regressionLine: "#fbbf24", // amber-400 trendline
  outlierDot: "#fb7185", // rose-400
  gridLine: "currentColor",
  axisText: "currentColor",
} as const;
