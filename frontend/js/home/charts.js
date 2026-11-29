import { $, $$ } from "./dom.js";

/** Vẽ dữ liệu minh hoạ có seed cố định; đây không phải dữ liệu thật. */
export function initCharts() {
  function series(n, seed, base, amp, trend) {
    let s = seed;
    return Array.from({ length: n }, (_, i) => {
      s = (s * 9301 + 49297) % 233280;
      return (
        base +
        (trend * i) / (n - 1) +
        Math.sin(i * 0.9 + seed) * amp * 0.5 +
        (s / 233280 - 0.5) * amp
      );
    });
  }
  function curve(points) {
    return points.reduce((d, p, i) => {
      if (!i) return `M${p[0]},${p[1]}`;
      const q = points[i - 1],
        m = (q[0] + p[0]) / 2;
      return d + `C${m},${q[1]} ${m},${p[1]} ${p[0]},${p[1]}`;
    }, "");
  }
  function chartPath(points, col, id, height, alpha, delay = 0) {
    const d = curve(points);
    return `<defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop stop-color="${col}" stop-opacity="${alpha}"/><stop offset="1" stop-color="${col}" stop-opacity="0"/></linearGradient></defs><path class="chart-fill" d="${d}L${points.at(-1)[0]},${height}L0,${height}Z" fill="url(#${id})"/><path class="draw" style="transition-delay:${delay}s" d="${d}" pathLength="1" fill="none" stroke="${col}" stroke-width="${height === 30 ? 1.6 : delay ? 1.6 : 2}" vector-effect="non-scaling-stroke"/>`;
  }
  $$(".spark").forEach((el, i) => {
    let v = series(
        14,
        ...[
          [3, 20, 7, 10],
          [7, 18, 6, 9],
          [11, 22, 6, -6],
          [5, 12, 4, 14],
        ][i],
      ),
      min = Math.min(...v),
      max = Math.max(...v);
    el.innerHTML = chartPath(
      v.map((v, i) => [(i * 200) / 13, 28 - ((v - min) / (max - min)) * 24]),
      el.dataset.color,
      "spark" + i,
      30,
      0.35,
    );
  });
  const spend = series(30, 2, 90, 26, 60),
    win = series(30, 9, 70, 22, 30),
    max = Math.max(...spend, ...win) + 10,
    points = (v) => v.map((v, i) => [(i * 600) / 29, 178 - (v / max) * 160]),
    sp = points(spend);
  $(".area").innerHTML =
    Array.from(
      { length: 5 },
      (_, i) =>
        `<path d="M0 ${12 + i * 41.5}H600" stroke="rgba(170,201,255,.08)"/>`,
    ).join("") +
    chartPath(sp, "#64a4ff", "spend", 190, 0.42) +
    chartPath(points(win), "#ff8fd8", "win", 190, 0.22, 0.2) +
    `<g class="marker"><path d="M${sp[22][0]} 5V190" stroke="rgba(210,226,255,.25)" stroke-dasharray="4 5"/><circle cx="${sp[22][0]}" cy="${sp[22][1]}" r="4.5" fill="#10284d" stroke="#a2c6ff" stroke-width="2"/></g>`;
  $$(".segmented button").forEach((b) =>
    b.addEventListener("click", () => {
      $$(".segmented button").forEach((x) => {
        x.classList.remove("active");
        x.setAttribute("aria-pressed", "false");
      });
      b.classList.add("active");
      b.setAttribute("aria-pressed", "true");
    }),
  );
}
