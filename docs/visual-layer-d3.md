# Visual layer với D3.js: thiết kế chi tiết

## 0. Điều chỉnh so với phác thảo trước

Thay vì trả về spec Vega-Lite hoặc ECharts, **Python trả "chart payload" theo schema riêng của nền tảng** (dữ liệu đã tổng hợp + thống kê + gợi ý), còn **Next.js dùng D3.js để dựng từng loại biểu đồ**. D3 là bộ công cụ toán học (scale, shape, layout, geo...), giúp xây dựng thư viện component biểu đồ gọn, đồng nhất và kiểm soát hoàn toàn.

---

## 1. Phân vai React và D3

Quy tắc quan trọng nhất: **React sở hữu DOM, D3 chỉ làm toán.**

| Việc | Ai làm |
|---|---|
| Tính scale, bin, layout, đường cong, cây, bản đồ | D3 (`d3-scale`, `d3-shape`, `d3-hierarchy`, `d3-geo`...) |
| Dựng `<svg>`, `<rect>`, `<path>`, trục, tooltip | React (JSX) |
| Hành vi tương tác cần thao tác DOM trực tiếp (brush, zoom) | D3 (`d3-brush`, `d3-zoom`) gắn vào `ref`, kết quả đẩy ngược về state React |
| Điểm rất dày (scatter lớn, hexbin, ma trận thiếu) | Canvas, vẫn dùng scale của D3 |

Import theo từng module (`d3-scale`, `d3-array`, `d3-shape`, `d3-format`, `d3-time-format`, `d3-scale-chromatic`...) thay vì cả gói `d3` để tối ưu kích thước bundle.

---

## 2. Hợp đồng dữ liệu giữa Python và Next

**Yêu cầu vẽ đơn lẻ** (`Next → Nest → Python`):
```json
POST /datasets/:id/charts
{
  "kind": "auto",
  "columns": ["amount"],
  "filters": [],
  "options": { "topN": 12, "bins": "auto", "resample": "auto" }
}
```

**Bảng Toàn cảnh 1-Pass (Auto-Dashboard không filter):**
```json
POST /datasets/:id/visual-board
```
Python đọc Parquet một lần duy nhất và trả về `VisualBoardResponse` gồm 3 nhóm biểu đồ hiển thị cùng lúc (`overview`, `relationships`, `distributions`) qua `VisualBoard.tsx`.

**Payload trả về** có phong bì chung, phần `data` và `stats` tùy theo `type` (`histogram`, `boxplot`, `bar`, `timeseries`...), kèm `meta` (`rowsUsed`, `sampled`) và `hints` (`scale: "log"`, `reason`).

---

## 3. Cấu trúc code trong `apps/web`

```text
apps/web/src/features/charts/
  core/
    ChartFrame.tsx        # khung chung: tiêu đề, loading/error, xem bảng, xuất SVG/PNG/CSV, đổi thang log
    useChartSize.ts       # ResizeObserver → width
    Axis.tsx              # AxisBottom / AxisLeft dựng từ scale.ticks()
    Tooltip.tsx           # tooltip overlay tự đảo bên khi sát mép
    theme.ts              # màu theo kiểu dữ liệu (CSS variables / thân thiện mù màu)
    format.ts             # định dạng số/ngày/tiền (locale vi-VN)
    export.ts             # SVG → PNG, SVG, CSV
  charts/
    Sparkline.tsx         # nhúng trực tiếp trong bảng cột từ profile.json
    Histogram.tsx         # Freedman–Diaconis bins, đường trung vị/trung bình, thang log
    BoxPlot.tsx           # ngang, hỗ trợ 1 cột hoặc phân nhóm theo cột phân loại
    BarChart.tsx          # bar ngang top-N + nhóm "Khác" (isOther)
    TimeSeries.tsx        # scaleTime + curveMonotoneX + ngắt đoạn tại gap + d3-brush zoom
    Scatter.tsx           # Delaunay Voronoi nearest-point + đường hồi quy OLS + lưới mật độ 2D
    Heatmap.tsx           # Ma trận tương quan Pearson (-1..+1) & Bảng chéo 2 cột (crosstab)
    Treemap.tsx           # d3-hierarchy squarified treemap (1–2 cấp nhóm + trọng số số)
    Donut.tsx             # d3-shape pie/arc với chỉ số tổng ở tâm và chú giải tương tác
    LikertBar.tsx         # Thanh ngang phân kỳ 100% căn trục 0% tại trung lập + Net Agreement
    QQPlot.tsx            # Đối chiếu phân vị chuẩn tắc N(0,1) kiểm tra độ lệch & độ nhọn
    MissingMatrix.tsx     # Ma trận dữ liệu thiếu vẽ trên <canvas> (xuất PNG 2x)
  ChartRenderer.tsx       # registry: payload.type → component (dynamic import 11 biểu đồ)
```

---

## 4. Chi tiết từng loại biểu đồ

- **Sparkline (trong bảng cột):** Dữ liệu nằm sẵn trong `profile.json` (`numeric` → histogram 20 bin, `categorical` → top 5 thanh, `datetime` → ~30 điểm đường), bọc `React.memo`, không tốn thêm API call.
- **Histogram:** Python tính sẵn Freedman–Diaconis (tối đa 80 bin), gửi kèm `mean`, `median`, `skew` và `hints.scale = "log"` khi `|skew| > 2`.
- **BoxPlot:** Python gửi `q1`, `median`, `q3`, `whiskerLow`, `whiskerHigh`, `outliers[]` (giới hạn 200 điểm + `totalOutliers`); vẽ ngang, hỗ trợ tách nhóm bằng `scaleBand`.
- **BarChart (Phân loại & Thứ tự):** Bar ngang top-N, gom phần đuôi vào `"Khác"` (`isOther: true`), nhãn dài cắt ellipsis kèm tooltip đầy đủ.
- **TimeSeries:** Python tự chọn độ chi tiết (`hour`/`day`/`week`/`month`), đánh dấu khoảng trống (`null`) để `line.defined()` ngắt đường và downsample LTTB khi chuỗi quá dài.
- **Mở rộng tiếp theo (Bước 4–7):** Brush thời gian zoom ngữ nghĩa, Heatmap tương quan, MissingMatrix (Canvas), Scatter (Delaunay / Hexbin), Treemap, Donut, Likert, QQ-plot, Bản đồ (`d3-geo`).

---

## 5. Lộ trình tích hợp

1. `core/` (`ChartFrame`, `useChartSize`, `Axis`, `Tooltip`, `theme`, `format`, `export`) + `ChartRenderer`.
2. `Sparkline` nhúng trong bảng cột từ `profile.json`.
3. `Histogram`, `BarChart`, `BoxPlot`, `TimeSeries` + tab **Trực quan (UC3)**.
4. Brush zoom ngữ nghĩa, Heatmap tương quan, MissingMatrix.
5. Scatter (Delaunay/Hexbin) & recommender 2 cột nâng cao.
6. Treemap, Donut, Likert, QQ-plot, Map.
