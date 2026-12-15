# LaDe AI Engine: Spatio-Temporal Logistics & Trajectory Modeling

Hệ thống phân tích nhật ký sự kiện (Event Logs), khôi phục cấu trúc không gian ẩn và nghiên cứu mô hình dự đoán lộ trình / thời gian hoàn thành (Next-Stop Route Prediction & ETA) trên bộ dữ liệu **LaDe (Last-mile Delivery)** của Cainiao AI. Trọng tâm là khám phá quy luật vận hành chặng cuối và giải quyết các đặc thù địa hình phức tạp tại **Trùng Khánh (Chongqing)**.

Mục tiêu là tái tạo quy trình vận hành thực tế của shipper từ dữ liệu sự kiện và quỹ đạo GPS, khám phá cấu trúc không gian chưa được công bố trong dữ liệu gốc, sau đó đánh giá khả năng xây dựng các mô hình dự đoán thứ tự ghé điểm và thời gian hoàn thành tác nghiệp.

---

## 1. Bản thể học Thực thể & Phạm vi Bài toán (Entity Ontology)

Dữ liệu gốc là tập nhật ký sự kiện rời rạc kết hợp chuỗi tọa độ GPS. Dữ liệu không cung cấp danh mục người nhận, sở thích giao nhận, yêu cầu giao tận cửa hay bảng tọa độ bưu cục tĩnh. Vì vậy, hệ thống được mô hình hóa thuần túy từ các thực thể quan sát được, tuân thủ nguyên tắc **Data-First: không áp đặt bài toán ML hoặc giả định nghiệp vụ trước khi hiểu phân phối thực nghiệm**.

### 1.1. Đơn hàng (`order_id`) — Ràng buộc Mục tiêu Không gian - Thời gian
* **Bản chất:** Thực thể bị động, không gắn thiết bị định vị riêng; toàn bộ tọa độ chuyển trạng thái (`accept_gps`, `delivery_gps`, `pickup_gps`) và quỹ đạo di chuyển đều kế thừa từ thiết bị của shipper đang phụ trách gói hàng đó. Đơn hàng chỉ cung cấp tọa độ đích tĩnh (`lat`, `lng`, `aoi_id`) kèm ràng buộc thời gian.
* **Chiều giao hàng:** Có thời điểm nhận đơn (`accept_time`) và thời điểm hoàn tất giao (`delivery_time`).
* **Chiều lấy hàng:** Có khung giờ hẹn (`time_window_start`, `time_window_end`) và thời điểm hoàn tất lấy (`pickup_time`).
* **Phạm vi mô hình hóa:** Không dự đoán hành vi người nhận. Bài toán tập trung vào việc shipper tiếp cận vùng tọa độ mục tiêu và hoàn tất chuyển trạng thái đơn hàng.

### 1.2. Shipper (`courier_id` / `postman_id`) — Tác nhân Thực thi
Shipper là thực thể trực tiếp vận hành và tạo ra chuỗi dấu vết GPS liên tục. Hành vi vận hành chia thành hai pha:
* **Pha tiếp nhận mục tiêu (Reactive):** Shipper tiếp nhận luồng đơn hàng phát sinh theo luồng điều phối của hệ thống logistics. Số lượng và thời điểm đơn được giao tạo nên tải công việc đầu vào.
* **Pha thực thi (Active):** Sau khi nắm giữ tập đơn, shipper di chuyển trên mạng lưới đường bộ, lựa chọn thứ tự ghé các điểm và tác động ngược lại lên trạng thái của từng đơn thông qua các sự kiện hoàn tất.
* **Dấu vết dữ liệu:** Là thực thể duy nhất sở hữu chuỗi trạng thái GPS liên tục (`traj_20s`) và lịch sử tác nghiệp gắn với các đơn hàng.

### 1.3. Cấu trúc Không gian Ẩn & Hạ tầng (Latent Spatial Infrastructure)
Dữ liệu không cung cấp trực tiếp tọa độ bưu cục hoặc điểm tập kết. Các mã `region_id` và `from_dipan_id` chỉ là mã vùng quản lý, không thể mặc định xem là tọa độ trạm.
* **Latent Hubs / Depots:** Khám phá các vùng tập trung ping đầu ngày (`first ping of day`) và các cụm tọa độ nhận đơn (`accept_gps`) bằng thuật toán gom cụm mật độ phi tham số (DBSCAN / HDBSCAN), không giả định trước số cụm $K$.
* **Môi trường mạng lưới (`roads.csv` & `aoi_id`):** Cung cấp ngữ cảnh hạ tầng đường bộ và vùng mục tiêu để nghiên cứu cấu trúc không gian, bán kính sai lệch tiếp cận và đặc điểm vận hành theo địa hình.

---

## 2. Kiến trúc Dữ liệu Hợp nhất & Khái quát 6 Bảng Cốt lõi

Từ **17 file dữ liệu vật lý** trên Hugging Face (~2.88 GB), pipeline nạp và hợp nhất thành **6 bảng cốt lõi** thuộc **3 tầng dữ liệu**, đồng thời loại bỏ 3 file trích mẫu dư thừa ở thư mục gốc.

### 2.1. Sáu bảng dữ liệu chính thức (Được nạp & sử dụng)

| Tên bảng trong `dfs` | Nguồn dữ liệu gốc | Số dòng | Số cột gốc | Vai trò & Ngữ cảnh sử dụng |
| :--- | :--- | ---: | :---: | :--- |
| **`delivery_all`** | Gộp 5 file `delivery/{cq,hz,sh,yt,jl}.csv` | 4,514,661 | 17 | **Tầng vĩ mô giao hàng:** Nhật ký giao hàng 5 thành phố, có biến `city_std` để đối chiếu liên vùng. |
| **`pickup_all`** | Gộp 5 file `pickup/{cq,hz,sh,yt,jl}.csv` | 6,136,147 | 19 | **Tầng vĩ mô lấy hàng:** Nhật ký lấy hàng 5 thành phố, có thêm khung giờ hẹn lấy hàng. |
| **`delivery_traj_pkl`** | `data_with_trajectory_20s/delivery_five_cities.pkl.xz` | 934,299 | 15 | **Bảng cầu nối giao hàng:** Chứa khóa MD5 `delivery_user_id` để nối đơn giao vào quỹ đạo 20 giây. |
| **`pickup_traj_pkl`** | `data_with_trajectory_20s/pickup_five_cities.pkl.xz` | 1,123,309 | 19 | **Bảng cầu nối lấy hàng:** Chứa khóa MD5 `delivery_user_id` để nối đơn lấy vào quỹ đạo 20 giây. |
| **`traj_20s`** | `data_with_trajectory_20s/courier_detailed_trajectory_20s.pkl.xz` | 51,122,257 | 5 | **Tầng vi mô GPS:** Dòng ping vị trí liên tục khoảng 20 giây/lần của shipper (`50,874,443` ping sạch). |
| **`roads`** | `road-network/roads.csv` | 531,280 | 12 | **Hạ tầng không gian:** Dữ liệu mạng lưới đường bộ OSM theo từng thành phố. |

### 2.2. Khái quát chi tiết từng bảng thành câu chuẩn Event Log

#### Tầng 1: Nhật ký sự kiện toàn cảnh (`delivery_all`, `pickup_all`)
* **`delivery_all` (4,514,661 dòng, 17 cột):**
  > Trong ngày `ds`, tại thành phố `city_std` và vùng `region_id`, shipper `courier_id` tiếp nhận gói hàng `order_id` có đích đến yêu cầu tại (`lat`, `lng`), thuộc cụm `aoi_id` và loại khu vực `aoi_type`. Lúc `accept_time`, shipper bấm nhận đơn khi thiết bị ở (`accept_gps_lat`, `accept_gps_lng`) vào giây `accept_gps_time`; lúc `delivery_time`, shipper bấm hoàn tất giao khi thiết bị ở (`delivery_gps_lat`, `delivery_gps_lng`) vào giây `delivery_gps_time`.
* **`pickup_all` (6,136,147 dòng, 19 cột):**
  > Trong ngày `ds`, tại thành phố `city_std` và vùng `region_id`, shipper `courier_id` nhận lệnh thu gom gói hàng `order_id` tại điểm lấy (`lat`, `lng`), thuộc cụm `aoi_id` và loại khu vực `aoi_type`, với khung giờ hẹn `[time_window_start, time_window_end]`. Lúc `accept_time`, shipper nhận lệnh khi thiết bị ở (`accept_gps_lat`, `accept_gps_lng`) vào giây `accept_gps_time`; lúc `pickup_time`, shipper bấm hoàn tất lấy hàng khi thiết bị ở (`pickup_gps_lat`, `pickup_gps_lng`) vào giây `pickup_gps_time`.

#### Tầng 2: Nhật ký sự kiện cầu nối quỹ đạo (`delivery_traj_pkl`, `pickup_traj_pkl`)
* **`delivery_traj_pkl` (934,299 dòng, 15 cột):**
  > Trong ngày `ds`, tại thành phố `city_std` (vùng MD5 `from_dipan_id`), shipper `delivery_user_id` nhận gói hàng `order_id` có đích đến ở tọa độ mét phẳng (`poi_lat`, `poi_lng`), thuộc cụm `aoi_id` và loại khu vực `typecode`. Shipper nhận đơn lúc `receipt_time` tại (`receipt_lat`, `receipt_lng`) và ký hoàn tất lúc `sign_time` tại (`sign_lat`, `sign_lng`). Khoảng `[receipt_time, sign_time]` là cửa sổ thời gian để truy vấn chuỗi GPS tương ứng trong `traj_20s`.
* **`pickup_traj_pkl` (1,123,309 dòng, 19 cột):**
  > Trong ngày `ds`, tại thành phố `city_std` (vùng MD5 `from_dipan_id`), shipper `delivery_user_id` nhận lệnh lấy gói hàng `order_id` tại (`poi_lat`, `poi_lng`), thuộc cụm `aoi_id` và loại khu vực `typecode`, với khung hẹn `[book_start_time, expect_got_time]`. Shipper nhận lệnh lúc `accept_time` tại (`accept_gps_lat`, `accept_gps_lng`, `accept_gps_time`) và hoàn tất lấy lúc `got_time` tại (`got_gps_lat`, `got_gps_lng`, `got_gps_time`). Khoảng `[accept_time, got_time]` là cửa sổ thời gian để truy vấn chuỗi GPS tương ứng trong `traj_20s`.

#### Tầng 3: Dòng chảy vị trí liên tục & hạ tầng đường bộ (`traj_20s`, `roads`)
* **`traj_20s` (51,122,257 dòng gốc $\rightarrow$ 50,874,443 ping sạch, 5 cột):**
  > Trong ngày `ds`, tại thời điểm `gps_time`, thiết bị của shipper `postman_id` ghi nhận vị trí (`lat`, `lng`) trong hệ tọa độ mét phẳng ẩn danh. Chuỗi ping khoảng 20 giây/lần phản ánh quỹ đạo di chuyển vật lý của shipper và mọi gói hàng đang nằm trên xe tại thời điểm tương ứng.
* **`roads` (531,280 dòng, 12 cột):**
  > Mỗi bản ghi đại diện cho một đoạn đường OSM `osm_id` thuộc thành phố `city`, có cấp đường `fclass` (`code`), hình học `geometry` dạng WKT `LINESTRING` trong hệ mét `EPSG:3857`, chiều lưu thông `oneway`, cao độ tương đối `layer`, cờ cầu `bridge`, cờ hầm `tunnel` và giới hạn tốc độ `maxspeed`.

### 2.3. Ba file trích mẫu dư thừa (Không nạp vào Pipeline)

Ba file ở thư mục gốc Hugging Face thực chất chỉ là các tập con preview của nhóm dữ liệu có quỹ đạo trong `data_with_trajectory_20s/`. Chúng có cấu trúc cột giống hệt nhưng thiếu dữ liệu nên bị loại bỏ để tránh trùng lặp:

| File bị loại bỏ | Quy mô | Bảng đầy đủ tương ứng | Tỷ lệ xấp xỉ |
| :--- | :--- | :--- | :---: |
| `delivery_five_cities.csv` | 472,419 dòng, 15 cột | `delivery_traj_pkl` (934,299 dòng) | 50.5% |
| `pickup_five_cities.csv` | 531,115 dòng, 19 cột | `pickup_traj_pkl` (1,123,309 dòng) | 47.3% |
| `courier_detailed_trajectory.zip` | 8,888,199 dòng, 5 cột | `traj_20s` (51,122,257 dòng) | 17.4% |

---

## 3. Cấu trúc Thư mục & Danh mục Chi tiết 17 File Nguồn

### 3.1. Cây thư mục trên Hugging Face (`Cainiao-AI/LaDe`)

```text
LaDe/
├── courier_detailed_trajectory.zip
├── delivery_five_cities.csv
├── pickup_five_cities.csv
├── data_with_trajectory_20s/
│   ├── courier_detailed_trajectory_20s.pkl.xz
│   ├── delivery_five_cities.pkl.xz
│   └── pickup_five_cities.pkl.xz
├── delivery/
│   ├── delivery_cq.csv
│   ├── delivery_hz.csv
│   ├── delivery_sh.csv
│   ├── delivery_yt.csv
│   └── delivery_jl.csv
├── pickup/
│   ├── pickup_cq.csv
│   ├── pickup_hz.csv
│   ├── pickup_sh.csv
│   ├── pickup_yt.csv
│   └── pickup_jl.csv
└── road-network/
    └── roads.csv
```

### 3.2. Quy mô 10 bảng Event Log theo từng thành phố

| Nhóm | File nguồn | Thành phố (`city_std`) | Số dòng |
| :--- | :--- | :--- | ---: |
| Delivery | `delivery_cq.csv` | Chongqing | 931,351 |
| Delivery | `delivery_hz.csv` | Hangzhou | 1,861,600 |
| Delivery | `delivery_sh.csv` | Shanghai | 1,483,864 |
| Delivery | `delivery_yt.csv` | Yantai | 206,431 |
| Delivery | `delivery_jl.csv` | Jilin | 31,415 |
| **Tổng Delivery** | **`delivery_all`** | **5 thành phố** | **4,514,661** |
| Pickup | `pickup_cq.csv` | Chongqing | 1,172,703 |
| Pickup | `pickup_hz.csv` | Hangzhou | 2,130,456 |
| Pickup | `pickup_sh.csv` | Shanghai | 1,424,406 |
| Pickup | `pickup_yt.csv` | Yantai | 1,146,781 |
| Pickup | `pickup_jl.csv` | Jilin | 261,801 |
| **Tổng Pickup** | **`pickup_all`** | **5 thành phố** | **6,136,147** |

### 3.3. Schema cột gốc của các bảng dữ liệu

| Nhóm bảng | Tên bảng | Số dòng | Số cột | Danh sách cột gốc |
| :--- | :--- | ---: | :---: | :--- |
| Giao hàng toàn cảnh | `delivery_all` | 4,514,661 | 17 | `order_id`, `region_id`, `city`, `courier_id`, `lng`, `lat`, `aoi_id`, `aoi_type`, `accept_time`, `accept_gps_time`, `accept_gps_lng`, `accept_gps_lat`, `delivery_time`, `delivery_gps_time`, `delivery_gps_lng`, `delivery_gps_lat`, `ds` |
| Lấy hàng toàn cảnh | `pickup_all` | 6,136,147 | 19 | `order_id`, `region_id`, `city`, `courier_id`, `accept_time`, `time_window_start`, `time_window_end`, `lng`, `lat`, `aoi_id`, `aoi_type`, `pickup_time`, `pickup_gps_time`, `pickup_gps_lng`, `pickup_gps_lat`, `accept_gps_time`, `accept_gps_lng`, `accept_gps_lat`, `ds` |
| Cầu nối giao hàng | `delivery_traj_pkl` | 934,299 | 15 | `order_id`, `from_dipan_id`, `from_city_name`, `delivery_user_id`, `poi_lng`, `poi_lat`, `aoi_id`, `typecode`, `receipt_time`, `receipt_lng`, `receipt_lat`, `sign_time`, `sign_lng`, `sign_lat`, `ds` |
| Cầu nối lấy hàng | `pickup_traj_pkl` | 1,123,309 | 19 | `order_id`, `from_dipan_id`, `from_city_name`, `delivery_user_id`, `accept_time`, `book_start_time`, `expect_got_time`, `poi_lng`, `poi_lat`, `aoi_id`, `typecode`, `got_time`, `got_gps_time`, `got_gps_lng`, `got_gps_lat`, `accept_gps_time`, `accept_gps_lng`, `accept_gps_lat`, `ds` |
| Quỹ đạo GPS | `traj_20s` | 51,122,257 | 5 | `ds`, `postman_id`, `gps_time`, `lat`, `lng` |
| Hạ tầng đường | `roads` | 531,280 | 12 | `osm_id`, `code`, `fclass`, `name`, `ref`, `oneway`, `maxspeed`, `layer`, `bridge`, `tunnel`, `city`, `geometry` |

---

## 4. Quy tắc Tiền xử lý & Lưu ý Kỹ thuật (Data Engineering Caveats)

### 4.1. Hai luồng trích xuất độc lập & Quy tắc định danh Shipper
Hai nhánh dữ liệu sự kiện trong bộ LaDe xuất phát từ **hai luồng trích xuất (data pipelines) độc lập** với cơ chế ẩn danh khác nhau, không cung cấp bảng ánh xạ chéo giữa hai hệ ID:

* **Nhánh Toàn cảnh (`delivery_all`, `pickup_all`):** Sử dụng mã định danh số nguyên `courier_id` và tọa độ địa lý thật (WGS84 $\rightarrow$ `EPSG:3857`). Nhánh này dùng độc lập để phân tích thống kê vĩ mô và đối chiếu trực tiếp với mạng lưới đường bộ `roads.csv`.
* **Nhánh Quỹ đạo (`delivery_traj_pkl`, `pickup_traj_pkl`, `traj_20s`):** Toàn bộ ID đều bị băm **MD5 32 ký tự** và tọa độ được biến đổi sang hệ mét phẳng ẩn danh.

**Quy tắc xử lý bắt buộc:**
1. **Tuyệt đối không ánh xạ `courier_id` sang `postman_id`:** Coi hai nhánh là hai nguồn dữ liệu độc lập, không suy đoán hay ghép nối chéo giữa `*_all` và `traj_20s`.
2. **Chỉ nối nội bộ trong Nhánh Quỹ đạo (`1-to-1` qua khóa MD5):** Lọc `delivery_user_id` trong `delivery_traj_pkl` hoặc `pickup_traj_pkl` theo thành phố chuẩn `city_std`, sau đó dùng tập mã MD5 này để truy vấn đúng `postman_id` trong `traj_20s` theo ngày `ds` và cửa sổ thời gian sự kiện.

### 4.2. Hai hệ quy chiếu không gian độc lập (`EPSG:3857` vs. Planar CRS ẩn danh)
Dù ở Giai đoạn 0 các bảng sự kiện đều được bổ sung cặp cột chuẩn hóa `*_x_m`, `*_y_m` để thống nhất quy ước đặt tên đơn vị mét, giá trị tọa độ bên trong thuộc về **hai hệ quy chiếu (CRS) khác nhau**, không thể trộn lẫn:

1. **Hệ tọa độ địa lý thật — WGS84 $\rightarrow$ Web Mercator (`EPSG:3857`):**
   * Áp dụng cho `delivery_all`, `pickup_all` và `roads.csv`.
   * `delivery_all` / `pickup_all` ban đầu lưu tọa độ địa lý WGS84 theo độ (`lat`, `lng`), sau đó được quy đổi sang `EPSG:3857` theo đơn vị mét (`target_x_m`, `target_y_m`, `accept_x_m`, `accept_y_m`, `end_x_m`, `end_y_m`).
   * `roads.csv` vốn lưu sẵn hình học `LINESTRING` trong hệ `EPSG:3857`.
   * Tọa độ phản ánh vị trí địa lý tuyệt đối nên đối chiếu trực tiếp được với mạng lưới đường bộ thực tế (ví dụ tại Trùng Khánh: tâm đường `X = 11,859,758 m, Y = 3,459,280 m` khớp với tâm đơn hàng `X = 11,858,358 m, Y = 3,449,639 m`).
2. **Hệ tọa độ mét phẳng ẩn danh (Anonymized Local Planar CRS):**
   * Áp dụng cho `delivery_traj_pkl`, `pickup_traj_pkl` (`poi_lng/lat`, `receipt_lng/lat`, `sign_lng/lat`, `got_gps_*`) và `traj_20s` (`lat`, `lng`).
   * Tọa độ đã được biến đổi tịnh tiến / xoay trục phẳng nhằm ẩn danh vị trí địa lý thật, nhưng **bảo toàn nguyên vẹn khoảng cách Euclid tính bằng mét** bên trong nhóm quỹ đạo.

**Hệ quả kỹ thuật:**
* Có thể tính khoảng cách, vận tốc và khớp sự kiện **bên trong cùng nhóm quỹ đạo** (`*_traj_pkl` $\leftrightarrow$ `traj_20s`).
* **Không được** chồng trực tiếp tọa độ của `traj_20s` / `*_traj_pkl` lên `roads.csv` hoặc lên tọa độ `EPSG:3857` của `*_all`.

### 4.3. Lọc nhiễu và tính khoảng cách trong `traj_20s`
Trong `traj_20s`, cột `lat` có miền giá trị quan sát khoảng `[0, 4.31e6]` và `lng` khoảng `[0, 4.06e6]` (tọa độ phẳng đơn vị mét, không phải độ WGS84).
* Lọc bỏ tọa độ nhiễu `(0, 0)` bằng điều kiện:
  ```python
  df = df[(df["lat"] > 1000) & (df["lng"] > 1000)]
  ```
* Tính khoảng cách dịch chuyển bằng công thức Euclid (không dùng Haversine):
  ```python
  distance = np.hypot(dx, dy)
  ```

### 4.4. Khuyết năm trong chuỗi thời gian (`MM-DD HH:MM:SS`)
Các cột thời gian không chứa năm nên cần ghép tiền tố năm giả định (ví dụ `"2022-"`) trước khi parse sang `datetime64`:
```python
pd.to_datetime("2022-" + time_string, format="%Y-%m-%d %H:%M:%S")
```
Năm được bổ sung chỉ là quy ước phục vụ tính toán chênh lệch thời gian.

### 4.5. Cột WKT không bọc ngoặc kép trong `roads.csv`
Cột `geometry` chứa chuỗi `LINESTRING(...)` có dấu phẩy ngăn cách tọa độ đỉnh bên trong nên phải tách tối đa `11` dấu phẩy đầu tiên trên mỗi dòng:
```python
line.split(sep, 11)
```

### 4.6. Từ điển ánh xạ tên cột nghiệp vụ & Biến chuẩn hóa sau Giai đoạn 0

| Ý nghĩa nghiệp vụ | Bảng thành phố (`*_all`) | Bảng quỹ đạo (`*_traj_pkl`) |
| :--- | :--- | :--- |
| **Tọa độ mục tiêu** | `(lat, lng)` $\rightarrow$ `(target_x_m, target_y_m)` | `(poi_lat, poi_lng)` $\rightarrow$ `(target_x_m, target_y_m)` |
| **Nhận đơn giao** | `accept_time` | `receipt_time` |
| **Hoàn tất giao** | `delivery_time` | `sign_time` |
| **Nhận lệnh lấy** | `accept_time` | `accept_time` |
| **Hoàn tất lấy** | `pickup_time` | `got_time` |

* **Đồng nhất khóa thành phố:** Toàn bộ 6 bảng đều sử dụng cột khóa chuẩn **`city_std`** (`Chongqing`, `Hangzhou`, `Shanghai`, `Yantai`, `Jilin`) thay cho `city` và `from_city_name` gốc.
* **Thuộc tính văn bản trên `roads`:** Hai cột `name` và `ref` đã được quy đổi thành cờ nhị phân **`has_name`** và **`has_ref`** (xóa chuỗi văn bản gốc để tiết kiệm bộ nhớ).

### 4.7. Hạn chế của `roads["maxspeed"]`
* Có `524,280 / 531,280` đoạn đường khuyết `maxspeed` (**98.7%** `NaN`), và các giá trị còn lại chứa nhiều biển tốc độ nội khu 3–6 km/h không đại diện cho vận tốc lưu thông thực tế.
* Do đó, loại bỏ `maxspeed` khỏi nhóm biến dự đoán vận tốc; vận tốc di chuyển thực tế phải được ước lượng trực tiếp từ chuỗi `traj_20s`.

---

## 5. Kế hoạch Thực nghiệm EDA & Modeling (Data-First Roadmap)

Toàn bộ quá trình thăm dò dữ liệu tuân thủ nguyên tắc **thống kê phân phối thực nghiệm trên Event Log và Vector Trajectory trước khi áp đặt tri thức miền hoặc giả định về cấu trúc mạng lưới**.

### Giai đoạn 0: Tiền xử lý, Làm sạch & Đồng bộ Hệ quy chiếu — ✅ Đã thực hiện
* Gộp 10 file sự kiện lẻ thành `delivery_all` và `pickup_all`, loại bỏ 3 file trích mẫu dư thừa.
* Chuẩn hóa tên 5 thành phố thành `city_std`: `Chongqing`, `Hangzhou`, `Shanghai`, `Yantai`, `Jilin`.
* Parse toàn bộ cột thời gian từ định dạng `MM-DD HH:MM:SS` sang `datetime64`.
* Lọc bỏ tọa độ nhiễu `(0, 0)` trên `traj_20s`, giữ lại `50,874,443` ping sạch (99.52%).
* Chuyển tọa độ WGS84 của `delivery_all` và `pickup_all` sang `EPSG:3857` để khớp trực tiếp với `roads.csv`; trích xuất `length_m`, `mid_x_m`, `mid_y_m` từ WKT `LINESTRING`.
* Chuyển `name`, `ref` trong `roads` thành cờ nhị phân `has_name`, `has_ref` và loại bỏ `maxspeed` (98.7% `NaN`).

### Giai đoạn 1: Giải phẫu Event Log & Kiểm toán Toàn vẹn Dữ liệu — 🔄 Đang thực hiện
* Thống kê quy mô, tỷ lệ khuyết thiếu và phân phối dữ liệu của 6 bảng chính sau làm sạch.
* Đo tỷ lệ giao nhau (`order_id`) giữa tầng Event Log toàn cảnh (`*_all`) và tầng quỹ đạo (`*_traj_pkl`) theo từng thành phố.
* Kiểm toán tính nhân quả thời gian (`accept_time <= delivery_time` ở chiều giao; `accept_time <= pickup_time` ở chiều lấy) và tỷ lệ tuân thủ khung giờ hẹn lấy hàng.
* Đo độ trễ đồng bộ thiết bị (`gps_lag = *_gps_time - *_time`) để xác định ngưỡng lọc GPS chụp trễ.
* Thống kê độ lệch không gian giữa tọa độ mục tiêu (`lat`, `lng`) với tọa độ hoàn tất thực tế (`delivery_gps` / `pickup_gps`), mật độ cầu/hầm trên `roads` và tỷ lệ rớt gói tin trên `traj_20s` ($\Delta t > 25\text{s}$).

### Giai đoạn 2: Khôi phục Cấu trúc Không gian Ẩn (Latent Hub & AOI Discovery) — ⏳ Chưa thực hiện
* Gom cụm theo mật độ bằng DBSCAN / HDBSCAN trên điểm ping đầu ngày (`first ping of day`) và cụm tọa độ nhận đơn (`accept_gps`) để khám phá vị trí điểm xuất phát / điểm tập kết tiềm năng mà không giả định trước số lượng trạm $K$.
* Kiểm tra độ ổn định của cụm theo ngày và theo shipper để tránh nhầm điểm dừng ngẫu nhiên với bưu cục.
* Tính bán kính sai lệch tiếp cận (`R_prior`) theo từng `aoi_id` và đối chứng giữa Trùng Khánh với 4 thành phố còn lại (`Hangzhou`, `Shanghai`, `Yantai`, `Jilin`).

### Giai đoạn 3: Thống kê Động học Bị động $\rightarrow$ Chủ động của Shipper — ⏳ Chưa thực hiện
* **Pha tiếp nhận mục tiêu (Reactive):** Phân tích tần suất đơn hàng phát sinh theo khung giờ, kích thước lô đơn gom cùng lúc (batch size), sản lượng đơn/ngày của từng shipper và quan hệ với khung giờ hẹn.
* **Pha thực thi (Active):** Phân tích nhịp lấy mẫu GPS ($\Delta t \approx 20\text{s}$), tỷ lệ rớt ping, phổ bước dịch chuyển vector Euclid ($\Delta d$, mét) và phân phối thời lượng các chuỗi đứng yên liên tục ($\le 10\text{ m}$).
* Tìm ngưỡng tách tự nhiên giữa *dừng ngắn* (khoảng 20–40 giây) và *dừng tác nghiệp phức tạp* (khoảng 1–5+ phút) dựa trên phân phối thực nghiệm.

### Giai đoạn 4: Tái tạo Chuỗi Phục vụ & Chốt Kiến trúc Mô hình — ⏳ Chưa thực hiện
* Chiếu các mốc `delivery_time` / `pickup_time` lên chuỗi dừng quỹ đạo của shipper để tái tạo thứ tự ghé điểm thực tế (`Actual Visit Sequence`).
* Đối chiếu chuỗi ghé điểm thực tế với mạng lưới đường bộ `roads.csv` trong phạm vi hệ quy chiếu cho phép.
* Xây dựng nhãn sạch (`Clean Ground-Truth`) và thiết kế pipeline cho hai bài toán dự đoán cốt lõi:
  1. **Next-Stop Prediction:** Dự đoán mục tiêu / điểm dừng tiếp theo của shipper dựa trên trạng thái quỹ đạo và tập đơn chưa hoàn thành.
  2. **ETA Prediction:** Dự đoán thời gian hoàn thành, tách riêng `Travel Time` (thời gian di chuyển) và `Service Dwell Time` (thời gian dừng tác nghiệp tại điểm đến).

---

## 6. Kết quả Kiểm toán Bước đầu — Trùng Khánh (`city_std == 'Chongqing'`)

### 6.1. Quy mô thực thể chiều Giao (`delivery_all`)

| Chỉ số | Kết quả |
| :--- | ---: |
| Số đơn hàng | 931,351 |
| Số shipper tác nghiệp | 1,494 |
| Số cụm khu vực (`aoi_id`) | 17,451 |

### 6.2. Sai lệch tiếp cận mục tiêu (Gate/Post Offset)
* **`11.77%` (~109,620 đơn hàng)** tại Trùng Khánh có tọa độ hoàn thành thực tế (`delivery_gps`) lệch khỏi ngưỡng bán kính chuẩn `R_prior` của chính `aoi_id` đó.
* Ở một số cụm địa hình dốc điển hình, trung vị khoảng cách lệch ghi nhận lên tới **815 m – 1,011 m**.
* **Giả thuyết cần kiểm chứng:** Shipper có thể hoàn tất tác nghiệp tại các điểm tập kết hoặc điểm tiếp cận thuận tiện dưới chân dốc thay vì di chuyển trực tiếp đến tọa độ mục tiêu. Tuy nhiên, độ lệch GPS tự nó chưa đủ khẳng định nguyên nhân; cần đối chiếu thêm với chuỗi dừng, địa hình và mạng lưới đường bộ trước khi kết luận.

---

## 7. Định hướng Bài toán Mô hình hóa (Modeling Scope)

Sau khi hoàn tất kiểm toán dữ liệu và tái tạo chuỗi phục vụ, hệ thống tập trung đánh giá hai hướng mô hình hóa:

### 7.1. Next-Stop Prediction
* **Mục tiêu:** Dự đoán mục tiêu hoặc điểm dừng tiếp theo mà shipper sẽ phục vụ, dựa trên trạng thái tác nghiệp hiện tại và lịch sử di chuyển.
* **Đặc trưng đầu vào tiềm năng:** Lịch sử chuỗi điểm dừng của shipper, vị trí/thời điểm hiện tại trong `traj_20s`, tập đơn đang chờ xử lý, khoảng cách đến các mục tiêu còn lại, đặc điểm AOI và đặc trưng mạng lưới đường bộ (khi chuyển đổi CRS hợp lệ).
* **Điều kiện tiên quyết:** Cần tái tạo được thứ tự ghé điểm thực tế (`Actual Visit Sequence`) thay vì mặc định thứ tự thời gian trong Event Log chính là thứ tự di chuyển vật lý.

### 7.2. ETA Prediction
* **Mục tiêu:** Ước lượng thời gian hoàn thành một mục tiêu hoặc một chặng phục vụ, tách thành hai thành phần để tránh trộn lẫn thời gian di chuyển và thời gian tác nghiệp:
  $$\text{ETA} = \text{Travel Time} + \text{Service Dwell Time}$$
  * **Travel Time:** Thời gian di chuyển từ vị trí hiện tại đến mục tiêu tiếp theo.
  * **Service Dwell Time:** Thời gian dừng tại điểm đến để thực hiện tác nghiệp giao / nhận hàng.

### 7.3. Nguyên tắc chốt kiến trúc mô hình
Chỉ chốt kiến trúc ML/DL cụ thể sau khi đã xác định:
1. Nhãn dự đoán có thể tái tạo đáng tin cậy hay không.
2. Tỷ lệ bao phủ của quỹ đạo `traj_20s` đối với các sự kiện đơn hàng.
3. Mức độ nhiễu và độ trễ đồng bộ GPS (`gps_lag`).
4. Khả năng tổng quát hóa giữa các shipper, ngày và khu vực.
5. Mức độ cải thiện so với các baseline đơn giản.

---

## 8. Nguyên tắc Làm việc & Kiểm chứng Dữ liệu của Nhóm

1. **Không đồng nhất tọa độ mục tiêu với tọa độ hoàn tất:** Vị trí đơn hàng và vị trí thiết bị khi shipper xác nhận hoàn tất là hai đại lượng khác nhau, cần phân tích riêng.
2. **Không đồng nhất điểm dừng với điểm phục vụ:** Một chuỗi GPS đứng yên có thể là giao hàng, lấy hàng, nghỉ ngơi, chờ đợi hoặc nhiễu định vị; cần đối chiếu Event Log trước khi gán nhãn.
3. **Không mặc định điểm ping đầu ngày là bưu cục:** Đây chỉ là dấu hiệu để khám phá Latent Hubs, cần kiểm tra tính ổn định theo thời gian và nhiều shipper.
4. **Không nối trực tiếp hai hệ quy chiếu:** Tọa độ quỹ đạo đã ẩn danh không thể overlay trực tiếp lên `roads.csv` hoặc tọa độ `EPSG:3857`.
5. **Không coi `maxspeed` là vận tốc thực tế:** Vận tốc di chuyển cần được ước lượng từ chuỗi GPS `traj_20s`.
6. **Không áp đặt ngưỡng dừng trước khi xem phân phối:** Các ngưỡng 10m, 20–40 giây và 1–5 phút chỉ là giả thuyết ban đầu để kiểm chứng bằng phân phối thực nghiệm.
7. **Kỷ luật báo cáo:** Chỉ đánh dấu hoàn thành giai đoạn khi có đầu ra kiểm toán thực nghiệm; phân biệt rõ giả thuyết với kết luận đã kiểm chứng, và luôn ghi rõ quy mô dữ liệu cùng bộ lọc khi công bố số liệu.