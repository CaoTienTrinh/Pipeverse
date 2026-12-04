# `@pipeverse/web` — Pipeverse Frontend

Giao diện web của Pipeverse xây dựng trên **Next.js 16.5 (Turbopack, App Router)**, **React 19**, **Tailwind CSS 4**, **shadcn/ui v4 (`@base-ui/react`)** và **Modular D3.js** (React sở hữu DOM, D3 chỉ làm toán).

## Các trang (Routes)
- `/` ([src/app/page.tsx](src/app/page.tsx)): Danh sách dataset trong workspace, nạp dữ liệu 2 chế độ (**Upload CSV/TSV/Excel/JSON/Parquet** & **Kết nối REST API**), nút dùng thử dataset mẫu 1-click, và thẻ kiểm tra kết nối hạ tầng (`/health/ready`).
- `/login`, `/register`: Đăng nhập / Đăng ký tài khoản (tự tạo Personal Workspace, lưu JWT trong `sessionStorage`).
- `/datasets/[id]` ([src/app/datasets/[id]/dataset-view.tsx](src/app/datasets/%5Bid%5D/dataset-view.tsx)): 5 tab phân tích hoàn chỉnh:
  1. **Tổng quan:** KPI kích thước, loại bộ dữ liệu Tầng 3, cảnh báo chất lượng, gợi ý Domain Pack, xem trước dữ liệu (DuckDB).
  2. **Cột & Kiểu dữ liệu:** Bảng cột kèm `Sparkline` D3, ghi đè 8 kiểu chính & 16 kiểu con Tầng 2, nút **Vẽ D3** cuộn thẳng tới biểu đồ cột.
  3. **Chất lượng & Làm sạch:** `MissingMatrix` (Canvas), gợi ý làm sạch 1-click, form tạo bước tùy chỉnh và lịch sử Version / Hoàn tác.
  4. **Trực quan D3.js:** `VisualBoard` toàn cảnh không filter (`POST /datasets/:id/visual-board`) hiển thị đồng thời 11 loại biểu đồ D3, thanh điều hướng sticky và xuất PNG/SVG/CSV.
  5. **Phân tích Kinh doanh:** Ánh xạ vai trò cột, KPI & tăng trưởng kỳ, Pareto 80/20 (**Treemap ↔ Bar Chart**), nhịp bán hàng theo thứ/giờ, và phân khúc **RFM** (**Donut** + danh sách khách hàng có nguy cơ rời bỏ).

## Lệnh phát triển
Chạy từ thư mục gốc monorepo:
```bash
yarn dev:web
yarn lint
yarn typecheck
yarn build:web
```
