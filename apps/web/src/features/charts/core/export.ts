import type { ChartPayload, TreemapNode } from "../types";

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function cloneSvgWithComputedStyles(svgEl: SVGSVGElement): SVGSVGElement {
  const clone = svgEl.cloneNode(true) as SVGSVGElement;
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");

  const origNodes = [svgEl, ...Array.from(svgEl.querySelectorAll("*"))];
  const cloneNodes = [clone, ...Array.from(clone.querySelectorAll("*"))];

  for (let i = 0; i < origNodes.length; i++) {
    const orig = origNodes[i];
    const target = cloneNodes[i];
    if (!target) continue;

    if (orig.getAttribute("data-export-ignore") === "true") {
      target.remove();
      continue;
    }

    const cs = window.getComputedStyle(orig);
    if (orig.getAttribute("fill") === "currentColor") {
      target.setAttribute("fill", cs.color);
    }
    if (orig.getAttribute("stroke") === "currentColor") {
      target.setAttribute("stroke", cs.color);
    }
  }

  const rootStyle = window.getComputedStyle(svgEl);
  clone.style.color = rootStyle.color;
  clone.style.fontFamily = rootStyle.fontFamily;
  return clone;
}

export function exportSvgElement(svgEl: SVGSVGElement | null, filename: string) {
  if (!svgEl) return;
  const clone = cloneSvgWithComputedStyles(svgEl);
  const serialized = new XMLSerializer().serializeToString(clone);
  const blob = new Blob([serialized], { type: "image/svg+xml;charset=utf-8" });
  triggerDownload(
    blob,
    filename.endsWith(".svg") ? filename : `${filename}.svg`,
  );
}

export function exportPngFromCanvas(
  canvasEl: HTMLCanvasElement | null,
  filename: string,
) {
  if (!canvasEl) return;
  canvasEl.toBlob((blob) => {
    if (blob) {
      triggerDownload(
        blob,
        filename.endsWith(".png") ? filename : `${filename}.png`,
      );
    }
  }, "image/png");
}

export function exportPngFromSvg(svgEl: SVGSVGElement | null, filename: string) {
  if (!svgEl) return;
  const rect = svgEl.getBoundingClientRect();
  const width = Math.max(400, Math.floor(rect.width));
  const height = Math.max(240, Math.floor(rect.height));

  const surfaceBg =
    window.getComputedStyle(document.body).backgroundColor || "#09090b";
  const resolvedBg =
    surfaceBg === "rgba(0, 0, 0, 0)" || surfaceBg === "transparent"
      ? "#09090b"
      : surfaceBg;

  const clone = cloneSvgWithComputedStyles(svgEl);
  const serialized = new XMLSerializer().serializeToString(clone);
  const svgUrl = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(serialized)}`;

  const img = new Image();
  img.onload = () => {
    const scale = 2;
    const canvas = document.createElement("canvas");
    canvas.width = width * scale;
    canvas.height = height * scale;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.scale(scale, scale);
    ctx.fillStyle = resolvedBg;
    ctx.fillRect(0, 0, width, height);
    ctx.drawImage(img, 0, 0, width, height);
    canvas.toBlob((blob) => {
      if (blob) {
        triggerDownload(
          blob,
          filename.endsWith(".png") ? filename : `${filename}.png`,
        );
      }
    }, "image/png");
  };
  img.src = svgUrl;
}

function flattenTreemapLeaves(
  node: TreemapNode,
  parentPath = "",
): Array<[string, string, number]> {
  if (!node.children || node.children.length === 0) {
    if (node.name === "root") return [];
    return [[parentPath || "—", node.name, node.value ?? 0]];
  }
  const nextParent =
    node.name === "root"
      ? ""
      : parentPath
        ? `${parentPath} / ${node.name}`
        : node.name;
  return node.children.flatMap((c) => flattenTreemapLeaves(c, nextParent));
}

export function payloadToTableRows(payload: ChartPayload): {
  headers: string[];
  rows: Array<Array<string | number>>;
} {
  switch (payload.type) {
    case "histogram":
      return {
        headers: ["Khoảng từ (x0)", "Đến (x1)", "Số lượng"],
        rows: payload.data.bins.map((b) => [b.x0, b.x1, b.count]),
      };
    case "bar":
      return {
        headers: ["Nhóm", "Số lượng", "Tỷ lệ (%)"],
        rows: payload.data.items.map((it) => [
          it.label,
          it.count,
          Math.round(it.ratio * 10000) / 100,
        ]),
      };
    case "boxplot":
      return {
        headers: [
          "Nhóm",
          "Số dòng",
          "Whisker thấp",
          "Q1",
          "Trung vị",
          "Q3",
          "Whisker cao",
          "Số ngoại lệ",
        ],
        rows: payload.data.groups.map((g) => [
          g.group,
          g.count,
          g.whiskerLow,
          g.q1,
          g.median,
          g.q3,
          g.whiskerHigh,
          g.totalOutliers,
        ]),
      };
    case "timeseries":
      return {
        headers: ["Thời gian", "Giá trị"],
        rows: payload.data.points.map((p) => [p.t, p.value ?? ""]),
      };
    case "scatter":
      return {
        headers: [
          payload.columns[0]?.name ?? "X",
          payload.columns[1]?.name ?? "Y",
          "Nhóm",
        ],
        rows: payload.data.points.map((p) => [p.x, p.y, p.group ?? "—"]),
      };
    case "heatmap":
      return {
        headers: ["Hàng (Y)", "Cột (X)", "Giá trị", "Số dòng"],
        rows: payload.data.cells.map((c) => [c.y, c.x, c.value, c.count]),
      };
    case "treemap":
      return {
        headers: ["Nhóm cha", "Nhánh", "Giá trị"],
        rows: flattenTreemapLeaves(payload.data.root),
      };
    case "donut":
      return {
        headers: ["Phân khúc", "Giá trị", "Tỷ trọng (%)"],
        rows: payload.data.slices.map((s) => [
          s.label,
          s.value,
          Math.round(s.ratio * 10000) / 100,
        ]),
      };
    case "likert":
      return {
        headers: [
          "Tiêu chí / Câu hỏi",
          "Net Agreement (%)",
          ...payload.data.categories,
        ],
        rows: payload.data.items.map((it) => [
          it.question,
          it.netAgreement,
          ...it.segments.map((seg) => `${Math.round(seg.ratio * 1000) / 10}%`),
        ]),
      };
    case "qqplot":
      return {
        headers: ["Phân vị chuẩn tắc (z)", "Phân vị thực nghiệm"],
        rows: payload.data.points.map((p) => [p.theoretical, p.sample]),
      };
    case "missing_matrix":
      return {
        headers: ["Tên cột", "Số ô thiếu", "Tỷ lệ thiếu (%)"],
        rows: payload.data.columns.map((c) => [
          c.name,
          c.missingCount,
          Math.round(c.missingRatio * 10000) / 100,
        ]),
      };
  }
}

export function exportPayloadCsv(payload: ChartPayload, filename: string) {
  const { headers, rows } = payloadToTableRows(payload);
  const escapeCsv = (val: string | number) => {
    const s = String(val);
    if (s.includes(",") || s.includes('"') || s.includes("\n")) {
      return `"${s.replace(/"/g, '""')}"`;
    }
    return s;
  };
  const csvLines = [
    headers.map(escapeCsv).join(","),
    ...rows.map((r) => r.map(escapeCsv).join(",")),
  ];
  const blob = new Blob(["\uFEFF" + csvLines.join("\n")], {
    type: "text/csv;charset=utf-8",
  });
  triggerDownload(
    blob,
    filename.endsWith(".csv") ? filename : `${filename}.csv`,
  );
}
