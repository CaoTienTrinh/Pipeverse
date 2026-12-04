# Đặc tả Sản phẩm & Use Cases

Tài liệu đặc tả hai nhóm người dùng mục tiêu, các use case theo luồng sử dụng (rõ đầu vào và đầu ra), bộ domain pack ban đầu, kịch bản mẫu và phạm vi MVP.

## 1. Hai nhóm người dùng và việc họ cần làm

| | Sinh viên / nhà nghiên cứu | Doanh nghiệp nhỏ |
|---|---|---|
| **Dữ liệu của họ** | File khảo sát, kết quả thí nghiệm, dataset tải về | Excel/CSV đơn hàng, doanh thu, tồn kho, khách hàng |
| **Câu hỏi điển hình** | "Dữ liệu này có gì? Có cần làm sạch không? Biến nào liên quan đến biến nào?" | "Tháng nào bán tốt? Sản phẩm nào kéo doanh thu? Khách nào sắp bỏ đi?" |
| **Dữ liệu có sẵn họ cần** | Dataset công khai để làm bài, so sánh, đối chứng | Thời tiết, lễ tết, giá thị trường để ghép với dữ liệu của mình |
| **Họ cần ở đầu ra** | Biểu đồ và bảng đưa vào báo cáo, kiểm định thống kê | Dashboard xem nhanh, lời giải thích đơn giản, không cần biết code |

---

## 2. Các use case theo luồng sử dụng

### UC1. Nhập dữ liệu và phân loại kiểu dữ liệu

Đây là use case nền, mọi thứ sau đều dựa vào nó. Người dùng upload file, hệ thống tự phân loại ở hai mức.

**Mức cột (từng biến):**

| Kiểu | Cách nhận diện | Biểu đồ gợi ý |
|---|---|---|
| Số liên tục (numeric) | Toàn số, nhiều giá trị khác nhau | Histogram, boxplot, QQ-plot |
| Phân loại (categorical) | Ít giá trị khác nhau, dạng chuỗi | Bar chart top-N, pie khi ít nhóm |
| Thứ tự (ordinal) | Phân loại có thứ bậc (thấp/vừa/cao, Likert 1–5) | Stacked bar, diverging bar |
| Thời gian (datetime) | Parse được ngày giờ | Line chart, heatmap theo thứ/giờ, phân rã mùa vụ |
| Văn bản (text) | Chuỗi dài, nhiều giá trị duy nhất | Phân phối độ dài, từ khóa nổi bật |
| Địa lý (geo) | Lat/lon, tên tỉnh/thành | Bản đồ điểm, choropleth |
| Định danh (ID) | Mỗi dòng một giá trị duy nhất | Không vẽ, chỉ gắn nhãn để loại khỏi phân tích |
| Boolean | Hai giá trị | Tỷ lệ, stacked bar |

**Mức bộ dữ liệu (cả file):** bảng thông thường (tabular), chuỗi thời gian, khảo sát, log sự kiện, văn bản, địa lý. Loại này quyết định hệ thống đề xuất bộ phân tích nào, kể cả domain pack phù hợp.

Người dùng luôn có thể sửa lại kết quả tự phân loại (ví dụ cột "Mã vùng" bị nhận nhầm là số).

### UC2. Xem tổng quát (Overview)

Một trang tóm tắt ngay sau khi upload:

- Số dòng, số cột, dung lượng, khoảng thời gian (nếu có cột thời gian).
- Bảng kiểu dữ liệu từng cột kèm tỷ lệ thiếu, số giá trị duy nhất.
- Cảnh báo tự động: cột thiếu quá nhiều, dòng trùng, cột hằng số, giá trị ngoại lệ, cột nghi là ID.
- Xem trước 20 dòng đầu và cuối.

### UC3. Trực quan hóa đặc tính của dữ liệu

- *Từng biến:* biểu đồ phân phối theo đúng kiểu ở bảng trên, kèm thống kê mô tả (trung bình, trung vị, độ lệch, phân vị).
- *Giữa các biến:* ma trận tương quan, scatter matrix, so sánh phân phối giữa các nhóm.
- *Dữ liệu thiếu:* biểu đồ ma trận missing để thấy thiếu theo cột hay theo cụm dòng.
- *Theo thời gian:* xu hướng, mùa vụ, điểm đổi chế độ.

### UC4. Kiểm tra chất lượng và làm sạch có hướng dẫn

Mỗi vấn đề phát hiện được đi kèm hành động gợi ý để người dùng chọn: điền thiếu (trung bình/trung vị/nội suy), loại trùng, xử lý ngoại lệ, chuẩn hóa định dạng ngày và số. Có ghi lại lịch sử các bước làm sạch để tái lập.

### UC5. Phân tích cơ bản (mọi domain)

So sánh nhóm (t-test, ANOVA, chi-square, có giải thích kết quả bằng lời), tương quan, xu hướng, phân nhóm khách hoặc quan sát (clustering cơ bản), phát hiện bất thường.

### UC6. Dữ liệu có sẵn từ nền tảng

- Duyệt catalog dữ liệu thu thập sẵn, xem trước, tải về hoặc dùng thẳng trong dashboard.
- **Ghép dữ liệu:** kéo dữ liệu có sẵn vào cạnh dữ liệu của mình theo cột thời gian hoặc địa lý (ví dụ doanh thu theo ngày + thời tiết theo ngày).

### UC7. Phân tích nâng cao theo domain

Mỗi domain pack mở thêm công cụ riêng (xem mục 3).

### UC8. Hỏi AI, báo cáo, chia sẻ

Hỏi bằng ngôn ngữ tự nhiên ("doanh thu tháng nào giảm và vì sao?"), AI trả lời kèm biểu đồ và truy vết được về phép tính gốc. Xuất báo cáo PDF/HTML, chia sẻ dashboard bằng link.

---

## 3. Đề xuất domain pack ban đầu

| Domain | Hợp nhóm nào | Công cụ nâng cao | Dữ liệu thu thập sẵn |
|---|---|---|---|
| **Kinh doanh nhỏ** (bán lẻ, F&B) | Doanh nghiệp nhỏ | Phân tích doanh thu theo sản phẩm/giờ/ngày, phân khúc khách (RFM), dự báo nhu cầu, giỏ hàng | Lịch lễ tết, thời tiết, giá nguyên liệu |
| **Khảo sát & thí nghiệm** | Sinh viên, nhà nghiên cứu | Phân tích Likert, kiểm định giả thuyết, độ tin cậy thang đo, so sánh nhóm | Dataset mở dùng cho học tập |
| **Chuỗi thời gian & thị trường** | Cả hai | Phát hiện regime/trạng thái, backtest, rủi ro, dự báo | Dữ liệu giá crypto/chứng khoán |

**Nhận xét lựa chọn ưu tiên:**
- Domain **Chuỗi thời gian & thị trường** tận dụng được ngay hạ tầng thu thập dữ liệu và kinh nghiệm chuỗi thời gian sẵn có, nên chi phí xây thấp nhất.
- Domain **Kinh doanh nhỏ** là nơi dễ thấy giá trị rõ nhất cho doanh nghiệp nhỏ.
- Domain **Khảo sát & thí nghiệm** gần với nhu cầu của sinh viên và dễ demo.

---

## 4. Hai kịch bản mẫu

- **Sinh viên làm đồ án khảo sát:** upload file 300 phản hồi → hệ thống nhận ra cột Likert, cột nhân khẩu học, cột văn bản mở → trang tổng quan báo 12% thiếu ở hai câu hỏi → gợi ý cách xử lý → xem phân phối từng câu → so sánh điểm giữa nam/nữ bằng kiểm định, kèm câu giải thích dễ hiểu → xuất biểu đồ vào báo cáo.
- **Chủ quán cà phê:** upload file đơn hàng 6 tháng → hệ thống nhận cột thời gian, sản phẩm, số tiền → trang tổng quan → heatmap doanh thu theo giờ và thứ → ghép thêm dữ liệu thời tiết thấy ngày mưa giảm bán đồ lạnh → AI trả lời "nên chuẩn bị gì cho tuần tới".

---

## 5. Phạm vi MVP & Trạng thái triển khai hiện tại

1. **UC1 + UC2 + UC3** (nhập đa định dạng + REST API, phân loại 3 tầng, tổng quan, Bảng Toàn cảnh D3.js 11 loại biểu đồ không filter): **Đã hoàn thành**.
2. **UC4** (làm sạch có hướng dẫn 5 nhóm thao tác + Version Parquet bất biến + Hoàn tác 1-click + `MissingMatrix`): **Đã hoàn thành**.
3. **UC5 / UC7 — Business Analyst (Domain Pack Bán lẻ/F&B):** **Đã hoàn thành phần lõi doanh nghiệp** (tự ánh xạ cột, KPIs + tăng trưởng kỳ, Pareto 80/20 Treemap/Bar, nhịp bán theo thứ/giờ, phân khúc RFM Donut + khách hàng có nguy cơ rời bỏ, nhận định tiếng Việt). *Kế tiếp:* kiểm định giả thuyết (`t-test`, `ANOVA`, `chi-square`), Survey/Timeseries Packs và Bản đồ `d3-geo`.
4. **UC6 (Catalog + Collector & ghép dữ liệu)** và **UC8 (AI hỏi đáp DuckDB read-only & xuất báo cáo/chia sẻ):** *Đang nằm trong lộ trình giai đoạn tiếp theo.*

| Use Case | Trạng thái | Thành phần chính trong repo |
|---|---|---|
| **UC1 — Nạp đa nguồn & Phân loại 3 tầng** | Hoàn thành | `multi_reader.py`, `api_connector.py` (chống SSRF), `detector.py` (8 kiểu + 16 kiểu con + 6 kiểu bộ dữ liệu) |
| **UC2 — Trang Tổng quan & DuckDB Preview** | Hoàn thành | `profiler.py` (cảnh báo chất lượng + `Sparkline`), `api/query.py`, Tab *Tổng quan* & *Cột & Kiểu dữ liệu* |
| **UC3 — Trực quan D3.js toàn cảnh (không filter)** | Hoàn thành | `charts/builder.py` (11 loại + `build_visual_board`), `VisualBoard.tsx`, `ChartFrame.tsx` (PNG/SVG/CSV) |
| **UC4 — Làm sạch có hướng dẫn & Version Rollback** | Hoàn thành | `cleaning/operations.py`, `clean_job`, `QualityCleaningPanel.tsx` (`MissingMatrix` + lịch sử version) |
| **UC5 / UC7 — Business Analyst (Retail Pack)** | Đạt lõi Retail | `packs/retail/business_analyst.py`, `BusinessAnalystPanel.tsx` *(kiểm định thống kê UC5 sẽ làm tiếp)* |
| **UC6 — Catalog & Ghép dữ liệu** | Chưa triển khai | Khung `collectors/`, bảng `catalog_sources` trong Prisma |
| **UC8 — Hỏi AI & Chia sẻ Dashboard** | Chưa triển khai | Khung `api/ask.py`, bảng `dashboards`, `chat_threads`, `chat_messages` trong Prisma |
