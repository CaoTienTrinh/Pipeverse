# Chốt Nguồn Dữ liệu Chuẩn (Source-of-Truth Specification)

- **Phiên bản:** v1.2 (Gate B — Honest Data Audit)
- **Bằng chứng kiểm kê vật lý:** `data/manifest/manifest.csv` và `data/manifest/raw.sha256` (17 tệp gốc).
  - *Ghi chú đối chiếu dung lượng (`unverified — pending manifest check`):* Tổng cộng các tệp liệt kê trong Mục 2 là **`2,746.92 MB`** (`2,318.14 MB` cho 14 tệp `core` + `428.78 MB` cho 3 tệp `excluded_sample`), chênh lệch `200.00 MB` so với ghi chú `2,946.92 MB` (~`2.88 GiB`) ở tài liệu trước; cần đối chiếu trực tiếp trên `manifest.csv` khi kiểm chứng.
- **Thư mục gốc cục bộ:** `D:\lade-ai-engine\data\`

## 1. Danh mục 14 tệp nguồn chính thức (6 bảng chuẩn hóa trong pipeline)

| Bảng chuẩn hóa | Nhóm tệp nguồn (`rel_path`) | Số tệp | Tổng số dòng | Số cột gốc | Cửa sổ `ds` | Hệ quy chiếu | Vai trò chuẩn trong dự án |
| :--- | :--- | :---: | ---: | :---: | :---: | :--- | :--- |
| **`delivery_all`** | `delivery/delivery_{cq,hz,sh,yt,jl}.csv` | 5 | `4,514,661` | 17 | `501`–`1031` (`184` ngày; riêng `Jilin` `163` ngày) | WGS84 $\rightarrow$ `EPSG:3857` | Nguồn chuẩn vĩ mô chiều giao hàng; đối chiếu trực tiếp `roads.csv`. |
| **`pickup_all`** | `pickup/pickup_{cq,hz,sh,yt,jl}.csv` | 5 | `6,136,147` | 19 | `501`–`1031` (`184` ngày; riêng `Shanghai` `177` ngày) | WGS84 $\rightarrow$ `EPSG:3857` | Nguồn chuẩn vĩ mô chiều lấy hàng kèm khung giờ hẹn. |
| **`delivery_traj_pkl`** | `data_with_trajectory_20s/delivery_five_cities.pkl.xz` | 1 | `934,299` | 15 | `321`–`420` (`31` ngày) | Mét phẳng ẩn danh | Bảng đơn hàng ẩn danh cầu nối chiều giao (`26.93%` khớp `traj_20s`; chỉ có 3 thành phố `CQ`, `HZ`, `SH`). |
| **`pickup_traj_pkl`** | `data_with_trajectory_20s/pickup_five_cities.pkl.xz` | 1 | `1,123,309` | 19 | `321`–`420` (`31` ngày) | Mét phẳng ẩn danh | Bảng đơn hàng ẩn danh cầu nối chiều lấy (`18.73%` khớp `traj_20s`; đủ 5 thành phố). |
| **`traj_20s`** | `data_with_trajectory_20s/courier_detailed_trajectory_20s.pkl.xz` | 1 | `51,122,257` | 5 | `321`–`420` (`31` ngày) | Mét phẳng ẩn danh | Dữ liệu quan sát vị trí ~20s/ping *(xem ghi chú phân tách 2 mốc `51,122,253` và `50,874,443` bên dưới)*. |
| **`roads`** | `road-network/roads.csv` | 1 | `531,280` | 12 | Tĩnh (`N/A`) | `EPSG:3857` | Đồ thị mạng lưới đường bộ OpenStreetMap 5 thành phố (`maxspeed` khuyết `98.68%` / `~98.7%`). |

### Ghi chú đối chiếu số ping của `traj_20s` (`51,122,257` dòng gốc — `pending log verification`)

- **Mốc `51,122,253` ping:** Tương ứng khi loại `4` dòng có tọa độ `(0, 0)` (được ghi ở tài liệu tổng hợp trước).
- **Mốc `50,874,443` ping (`99.52%`, loại `247,814` dòng = `0.48%`):** Đối chiếu với `coverage.md` cho thấy `247,814` dòng bị loại gồm `4` dòng tọa độ `(0, 0)` và `247,810` ping `UNMAPPED_IN_PKL` (ping của các `postman_id` không có trong `*_traj_pkl`); cần kiểm tra lại log lọc thực tế để chốt một định nghĩa thống nhất.

## 2. Chi tiết kiểm kê & mã băm SHA256 (trích xuất từ `manifest.csv`)

| Tệp nguồn (`rel_path`) | Trạng thái | Dung lượng (MB) | Số dòng | Số cột | SHA256 (16 ký tự đầu) |
| :--- | :--- | ---: | ---: | :---: | :--- |
| `delivery/delivery_cq.csv` | `core` | 138.35 | 931,351 | 17 | `114a35e9a31f817a` |
| `delivery/delivery_hz.csv` | `core` | 273.60 | 1,861,600 | 17 | `9969df2a5c79dadc` |
| `delivery/delivery_sh.csv` | `core` | 217.50 | 1,483,864 | 17 | `da875abddbb01ac3` |
| `delivery/delivery_yt.csv` | `core` | 30.07 | 206,431 | 17 | `aa5bca7fdaa8c89d` |
| `delivery/delivery_jl.csv` | `core` | 4.52 | 31,415 | 17 | `12e2cf4664dd5b44` |
| `pickup/pickup_cq.csv` | `core` | 181.70 | 1,172,703 | 19 | `d58248d1aca9cf15` |
| `pickup/pickup_hz.csv` | `core` | 320.26 | 2,130,456 | 19 | `390b80be91d9b1ff` |
| `pickup/pickup_sh.csv` | `core` | 217.76 | 1,424,406 | 19 | `ebc564f1b6235e09` |
| `pickup/pickup_yt.csv` | `core` | 181.38 | 1,146,781 | 19 | `00c049925a41d921` |
| `pickup/pickup_jl.csv` | `core` | 41.77 | 261,801 | 19 | `ac5b9f76605b544b` |
| `data_with_trajectory_20s/delivery_five_cities.pkl.xz` | `core` | 32.45 | 934,299 | 15 | `1502c01e794504a6` |
| `data_with_trajectory_20s/pickup_five_cities.pkl.xz` | `core` | 39.43 | 1,123,309 | 19 | `06f9c1db6cf136bb` |
| `data_with_trajectory_20s/courier_detailed_trajectory_20s.pkl.xz` | `core` | 418.34 | 51,122,257 | 5 | `61704f2735cafda3` |
| `road-network/roads.csv` | `core` | 221.01 | 531,280 | 12 | `52d3f4ccf33a32ce` |
| `delivery_five_cities.csv` | `excluded_sample` | 129.26 | 472,419 | 15 | `a22b49b57a0201a2` |
| `pickup_five_cities.csv` | `excluded_sample` | 146.93 | 531,115 | 19 | `966b5365d0a02422` |
| `courier_detailed_trajectory.zip` | `excluded_sample` | 152.59 | 8,888,199 | — | `68ca61378d552184` |

## 3. Quyết định loại trừ & phân nhánh chuẩn

1. **Loại bỏ 3 tệp bản cắt ở thư mục gốc (`428.78 MB`):** `delivery_five_cities.csv`, `pickup_five_cities.csv` và `courier_detailed_trajectory.zip` chỉ là bản trích mẫu con trùng lặp của 3 tệp trong `data_with_trajectory_20s/` (`50.56%`, `47.28%` và `17.39%` quy mô tương ứng).
2. **Tách biệt hai nhánh độc lập:**
  - **Nhánh A (Toàn cảnh vĩ mô & Hạ tầng):** `delivery_all` + `pickup_all` + `roads` (cửa sổ 184 ngày, tọa độ địa lý thực `EPSG:3857`).
  - **Nhánh B (Viễn trắc quỹ đạo):** `delivery_traj_pkl` + `pickup_traj_pkl` + `traj_20s` (cửa sổ 31 ngày, hệ mét phẳng ẩn danh, chỉ phân tích trên tập con giao thoa).