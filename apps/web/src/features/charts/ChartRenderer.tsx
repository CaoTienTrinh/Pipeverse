"use client";

import dynamic from "next/dynamic";
import { ChartFrame } from "./core/ChartFrame";
import type { ChartPayload } from "./types";

const Histogram = dynamic(() => import("./charts/Histogram"));
const BoxPlot = dynamic(() => import("./charts/BoxPlot"));
const BarChart = dynamic(() => import("./charts/BarChart"));
const TimeSeries = dynamic(() => import("./charts/TimeSeries"));
const Scatter = dynamic(() => import("./charts/Scatter"));
const Heatmap = dynamic(() => import("./charts/Heatmap"));
const Treemap = dynamic(() => import("./charts/Treemap"));
const Donut = dynamic(() => import("./charts/Donut"));
const LikertBar = dynamic(() => import("./charts/LikertBar"));
const QQPlot = dynamic(() => import("./charts/QQPlot"));
const MissingMatrix = dynamic(() => import("./charts/MissingMatrix"));

export function ChartRenderer({ payload }: { payload: ChartPayload }) {
  return (
    <ChartFrame payload={payload}>
      {({ useLogScale }) => {
        switch (payload.type) {
          case "histogram":
            return <Histogram payload={payload} useLogScale={useLogScale} />;
          case "boxplot":
            return <BoxPlot payload={payload} />;
          case "bar":
            return <BarChart payload={payload} />;
          case "timeseries":
            return <TimeSeries payload={payload} />;
          case "scatter":
            return <Scatter payload={payload} />;
          case "heatmap":
            return <Heatmap payload={payload} />;
          case "treemap":
            return <Treemap payload={payload} />;
          case "donut":
            return <Donut payload={payload} />;
          case "likert":
            return <LikertBar payload={payload} />;
          case "qqplot":
            return <QQPlot payload={payload} />;
          case "missing_matrix":
            return <MissingMatrix payload={payload} />;
          default:
            return null;
        }
      }}
    </ChartFrame>
  );
}
