# Visual Layer với D3.js: Kiến trúc & Chi tiết Triển khai

## 0. Nguyên tắc thiết kế

Thay vì trả về spec Vega-Lite hoặc ECharts, **Python trả `ChartPayload` (hoặc `VisualBoardResponse`) theo schema chuẩn hóa của Pipeverse** (dữ liệu đã tổng hợp + thống kê + gợi ý), còn **Next.js dùng các module toán học của D3.js kết hợp React JSX** để dựng từng loại biểu đồ đồng nhất, tối ưu kích thước bundle và kiểm soát hoàn toàn tương tác.

---

## 1. Phân vai React và D3

Quy tắc cốt lõi: **React sở hữu DOM, D3 chỉ làm toán.**

| Việc | Ai làm |
|---|---|
| Tính scale, bin, layout, đường cong, cây phân cấp, Voronoi/Delaunay | D3 (`d3-scale`, `d3-array`, `d3-shape`, `d3-hierarchy`, `d3-delaunay`, `d3-scale-chromatic`, `d3-format`, `d3-time-format`) |
| Dựng `<svg>`, `<rect>`, `<path>`, `<clipPath>`, trục, chú giải, tooltip | React (JSX) |
| Tương tác DOM trực tiếp (kéo chọn zoom thời gian) | D3 (`d3-brush`, `d3-selection`) gắn vào `<g ref>` rồi đẩy miền zoom về state React |
| Ma trận điểm dày (dữ liệu thiếu toàn bảng) | `<canvas>` độ phân giải `devicePixelRatio` kết hợp scale D3 (`scaleBand`, `scaleLinear`) |

---

## 2. Hợp đồng dữ liệu giữa Python và Next

### 2.1. Bảng Toàn cảnh 1-Pass (Auto-Dashboard không filter — mặc định ở Tab Trực quan)
```json
POST /datasets/:id/visual-board
```
Python đọc file Parquet **đúng 1 lần duy nhất**, tính toán đồng thời 3 nhóm biểu đồ và trả về `VisualBoardResponse`:
- **`overview` (Toàn bảng):** `MissingMatrix` (Canvas), `Heatmap` tương quan Pearson (khi có `≥ 2` cột số), `LikertBar` tổng hợp các cột thứ tự/khảo sát.
- **`relationships` (Quan hệ Đa biến):** `TimeSeries` (kèm `d3-brush` zoom), `Scatter` (tự quét cặp biến số có `|pearsonR|` lớn nhất + đường hồi quy OLS + tô màu nhóm), `BoxPlot` phân nhóm, `Heatmap` bảng chéo 2 chiều, `Treemap` phân cấp 1–2 tầng.
- **`distributions` (Chi tiết từng cột — bỏ qua cột `id` & `free_text`, tối đa 12 cột):** `Histogram` + `QQPlot` đặt cạnh nhau cho cột `numeric`, `Donut` cho `boolean`, `BarChart` cho `categorical` / `geo` / `ordinal`.

### 2.2. Yêu cầu vẽ đơn lẻ (dùng cho component nhúng như `MissingMatrix` ở tab Làm sạch)
```json
POST /datasets/:id/charts
{
  "kind": "auto",         // "auto" | 1 trong 11 loại biểu đồ
  "columns": ["amount"],  // 0..12 cột (0 cột cho ma trận toàn bảng)
  "filters": [],
  "options": { "topN": 12, "bins": "auto", "resample": "auto" }
}
```
Payload trả về tuân theo phong bì chuẩn `BaseChartPayload`: `type`, `version: 1`, `title`, `subtitle`, `columns`, `data`, `stats`, `meta` (`rowsUsed`, `sampled`) và `hints` (`scale: "log"`, `reason`).

---

## 3. Cấu trúc code trong `apps/web/src/features/charts/`

```text
apps/web/src/features/charts/
  VisualBoard.tsx         # Bảng Toàn cảnh không filter: Sticky nav, skeleton 2 cột, cân bằng span, cuộn mượt tới cột
  ChartRenderer.tsx       # Registry dynamic import cho đủ 11 loại biểu đồ
  types.ts                # Re-export toàn bộ ChartPayload & VisualBoard types từ @pipeverse/contracts
  core/
    ChartFrame.tsx        # Khung card đồng nhất chiều cao: Log toggle, Bảng/Đồ thị, PNG (SVG/Canvas 2x), SVG, CSV, footer meta
    useChartSize.ts       # ResizeObserver → width responsive
    Axis.tsx              # AxisBottom / AxisLeft / AxisLeftBand dựng từ scale.ticks()
    Tooltip.tsx           # Tooltip overlay tự đảo chiều khi sát mép phải
    theme.ts              # Bảng màu thân thiện mù màu theo kiểu dữ liệu, palette phân loại & Likert phân kỳ
    format.ts             # Định dạng số/phần trăm/ngày giờ locale vi-VN
    export.ts             # Copy computed colors cho SVG độc lập, xuất PNG 2x từ SVG/Canvas, chuyển bảng & xuất CSV cho 11 loại
  charts/
    Sparkline.tsx         # Nhúng trực tiếp trong bảng cột từ profile.json (React.memo, 0 API call thêm)
    Histogram.tsx         # Freedman–Diaconis (≤80 bin), đường trung vị/trung bình kèm chú giải, thang symlog
    BoxPlot.tsx           # Ngang, hỗ trợ 1 cột hoặc phân nhóm scaleBand, hiển thị ngoại lệ IQR
    BarChart.tsx          # Bar ngang top-N + "Khác" (isOther), hỗ trợ đếm tần suất hoặc tổng theo cột số
    TimeSeries.tsx        # scaleTime + curveMonotoneX + ngắt đoạn tại gap + d3-brush zoom + clipPath + Đặt lại Zoom
    Scatter.tsx           # Delaunay Voronoi nearest-point + đường hồi quy OLS (clipPath) + tô màu nhóm + Lưới mật độ 2D
    Heatmap.tsx           # Kép: Ma trận tương quan Pearson (RdBu -1..+1) & Bảng chéo (YlGnBu), thang màu & tự xoay nhãn X
    Treemap.tsx           # d3-hierarchy treemapSquarify (1–2 cấp + trọng số số), clipPath chống tràn chữ, nhóm "Khác"
    Donut.tsx             # d3-shape pie/arc, chỉ số tổng ở tâm, bố cục Grid responsive kèm chú giải tương tác
    LikertBar.tsx         # Thanh ngang phân kỳ 100% căn trục 0% tại trung lập + cột Net Agreement
    QQPlot.tsx            # Đối chiếu phân vị chuẩn tắc N(0,1) qua statistics.NormalDist.inv_cdf + chú giải
    MissingMatrix.tsx     # Ma trận dữ liệu thiếu vẽ trên <canvas> thích ứng Dark/Light theme + mini-bar tỷ lệ thiếu
```

---

## 4. Chi tiết 11 loại biểu đồ & Trạng thái hoàn thiện

| # | Loại biểu đồ (`type`) | Gói D3 chính | Điểm nổi bật đã triển khai | Trạng thái |
|---|---|---|---|---|
| 0 | `Sparkline` (nhúng bảng cột) | `d3-scale`, `d3-shape` | Đọc sẵn từ `profile.json` (`histogram`/`bar`/`timeseries`) | Hoàn thành |
| 1 | `histogram` | `d3-scale`, `d3-array` | Freedman–Diaconis bins, chú giải Trung vị/Trung bình, nút đổi `Thang Log` | Hoàn thành |
| 2 | `boxplot` | `d3-scale`, `d3-array` | Vẽ ngang, phân nhóm theo cột phân loại, chấm ngoại lệ (≤200 điểm + tổng) | Hoàn thành |
| 3 | `bar` | `d3-scale`, `d3-array` | Top-N + `"Khác"`, hỗ trợ cả tần suất lẫn tổng theo cột số (Pareto doanh thu) | Hoàn thành |
| 4 | `timeseries` | `d3-scale`, `d3-shape`, `d3-brush`, `d3-selection` | Auto resample, ngắt đoạn gap, LTTB downsample, kéo chuột zoom + `clipPath` | Hoàn thành |
| 5 | `scatter` | `d3-scale`, `d3-delaunay`, `d3-scale-chromatic` | Voronoi bắt điểm gần nhất, OLS regression (`r`, `ρ`, `R²`), tô màu nhóm, lưới mật độ 2D Polars | Hoàn thành |
| 6 | `heatmap` | `d3-scale`, `d3-scale-chromatic` | Ma trận tương quan Pearson `[-1, +1]` & bảng chéo 2 cột, thanh gradient & tự xoay nhãn | Hoàn thành |
| 7 | `treemap` | `d3-hierarchy`, `d3-scale` | Squarified 1–2 tầng, tách cột số/nhóm bất kể thứ tự, gom `"Khác"`, `<clipPath>` chống tràn chữ | Hoàn thành |
| 8 | `donut` | `d3-shape`, `d3-scale` | Vòng tròn tỷ trọng + chỉ số tâm + chú giải tương tác (nhúng cả RFM trong Business Analyst) | Hoàn thành |
| 9 | `likert` | `d3-scale` | Thanh phân kỳ 100% căn trung lập, tự sắp thang số & từ khóa Việt/Anh + `Net Agreement` | Hoàn thành |
| 10 | `qqplot` | `d3-scale`, `d3-delaunay` | Phân vị chuẩn tắc `NormalDist.inv_cdf`, xử lý cột hằng số `std=0`, hiển thị `skew` & `kurtosis` | Hoàn thành |
| 11 | `missing_matrix` | `d3-scale` + `<canvas>` | Vẽ dải dòng (≤120 bands) sắc nét `2x`, thích ứng Dark/Light theme, nhúng trong tab Làm sạch | Hoàn thành |
| 12 | `map` (`d3-geo`) | `d3-geo` | Bản đồ điểm tọa độ & choropleth tỉnh/thành Việt Nam | *Giai đoạn tiếp theo* |
