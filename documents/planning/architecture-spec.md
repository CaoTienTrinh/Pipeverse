# Đặc Tả Kiến Trúc Lý Thuyết Process Mining — Dữ Liệu Logistics LaDe

- **Cơ sở lý thuyết:** *Process Mining Handbook* (Chương 1, 2, 6, 7, 8, 9, 12, 14; Best Practices `BP5–BP12`).
- **Ràng buộc dữ liệu nguồn (đã kiểm toán ở Gate A & B):**
  1. **Cô lập 2 nhánh dữ liệu:** Nhánh CSV (`delivery_all`, `pickup_all`, 184 ngày `2022-05-01`–`2022-10-31`, tọa độ `WGS84`) và nhánh Pickle (`delivery_traj_pkl`, `pickup_traj_pkl`, `traj_20s`, 31 ngày, định danh băm MD5, tọa độ mét phẳng đã tịnh tiến/xoay trục để ẩn danh) có **0% giao nhau** về mọi loại khóa định danh.
  2. **Tách biệt quy trình Giao và Lấy:** `order_id` ở `delivery_all` và `pickup_all` tự tăng độc lập từ `0` (trùng giả `99.43%`), là hai quy trình vận hành độc lập.
  3. **Ràng buộc không gian & độ phân giải thời gian:** `roads.csv` dùng hệ tọa độ mét `EPSG:3857` (chỉ ghép được với nhánh CSV, không map-match được với `traj_20s`). Các cột thời gian chính (`accept_time`, `delivery_time`, `pickup_time`, `receipt_time`, `sign_time`) đều bị làm tròn xuống phút (`:00`); `got_gps_time` khuyết `85–92%`.

---

## 1. Kiến trúc tổng thể 2 luồng độc lập (`BP8`, `BP11`)

- **Luồng A — Flattened Event Logs (Vĩ mô, nhánh CSV):** Xây dựng 2 bảng Event Log tách biệt cho `Delivery` và `Pickup` từ `delivery_all` và `pickup_all`, kết hợp dữ liệu hạ tầng đường bộ `roads.csv` (`EPSG:3857`).
- **Luồng B — Sensor Event Abstraction & Event Knowledge Graph (Vi mô, nhánh Pickle):** Triển khai thí điểm trên tập **Trùng Khánh (`Chongqing`)** (`delivery_traj_pkl` + `traj_20s`), trừu tượng hóa quỹ đạo 20s bằng đặc trưng không gian–thời gian nội tại và mô hình hóa đa thực thể bằng **Event Knowledge Graph (EKG)**.

---

## 2. Đặc tả Luồng A: Trích xuất vòng đời XES & Xử lý mốc thời gian thô

### 2.1. Xoay bảng (Unpivot) theo chuẩn XES Transactional Lifecycle
- **Cơ sở lý thuyết:** Chương 1 (Mục 3.5), Chương 6 (Mục 2.4), Chương 7 (Mục 4.2), Chương 8 (Mục 1.4).
- Mỗi dòng trong bảng gốc là một *activity instance* hoàn chỉnh. Cần unpivot thành 2 sự kiện nguyên tử thông qua thuộc tính vòng đời `#type(e) ∈ {start, complete}`:
  - **Log Delivery (`delivery_all`):**
    - `(CaseID = order_id, Activity = "Delivery", Lifecycle = "start", Timestamp = accept_time)`
    - `(CaseID = order_id, Activity = "Delivery", Lifecycle = "complete", Timestamp = delivery_time)`
  - **Log Pickup (`pickup_all`):**
    - `(CaseID = order_id, Activity = "Pickup", Lifecycle = "start", Timestamp = accept_time)`
    - `(CaseID = order_id, Activity = "Pickup", Lifecycle = "complete", Timestamp = pickup_time)` *(không dùng `got_gps_time` để đảm bảo Completeness — Chương 6, Mục 5.1)*.
- **Phân tách hiệu năng thời gian (Time Perspective — Chương 8, Mục 1.4):**
  - $\text{Service Time} = \#\text{time}(e_{\text{complete}}) - \#\text{time}(e_{\text{start}})$ trên cùng một `order_id`.
  - $\text{Waiting Time}$ (thời gian nhàn rỗi/chờ nhận đơn kế tiếp) được đo khi nhóm chuỗi sự kiện theo `(courier_id, ds)`.

### 2.2. Quy tắc sắp xếp 3 bậc (Tie-Breaking Hierarchy) cho mốc thời gian làm tròn phút (`:00`)
- **Cơ sở lý thuyết:** Chương 1 (Mục 3.2), Chương 6 (Mục 5.1 & 5.3), Chương 7 (Mục 4.2 — *hardwired ordering field*), Chương 12 (Mục 3.2).
- Khi sắp xếp các sự kiện trong cùng một `order_id`, áp dụng bộ khóa ưu tiên:
  1. **Khóa chính (`timestamp` chuẩn hóa theo `BP6`):** `accept_time`, `delivery_time` / `pickup_time` (đã gắn năm `2022` và xử lý *rollover* đa ngày). Nếu khác phút: $t_1 < t_2 \Rightarrow e_1 \prec e_2$.
  2. **Khóa phụ bậc 1 (độ phân giải giây thực tế):** Nếu hai sự kiện trùng phút (`:00`), sử dụng `accept_gps_time` và `delivery_gps_time` / `pickup_gps_time` nếu cả hai không NULL, không đảo ngược thứ tự ngày/giờ và độ lệch so với giờ hệ thống nằm trong ngưỡng kiểm tra hợp lý (`BP10`, ví dụ $\le 300\text{s}$).
  3. **Khóa phụ bậc 2 (trường thứ tự cưỡng bức — `sort_rank`):** Nếu vẫn trùng timestamp hoặc khuyết/lệch GPS time, áp dụng quy tắc cứng: `start` (`sort_rank = 1`) luôn đứng trước `complete` (`sort_rank = 2`).
- **Gắn cờ minh bạch chất lượng (`BP10`):** Lưu cờ `is_same_minute_tiebroken` để thống kê tỷ lệ đơn có $\text{Service Time} = 0$ phút do làm tròn.

### 2.3. Phân loại Immutable vs. Mutable Timestamps (Chương 7, Mục 4.2)
| Nhóm cột thời gian | Nguyên mẫu (Archetype) | Quy tắc sử dụng |
| :--- | :--- | :--- |
| `accept_time`, `delivery_time`, `pickup_time` | `Timestamp – immutable` | Dùng làm trục thời gian chính để unpivot `start` / `complete` và dựng *control-flow*. |
| `accept_gps_time`, `delivery_gps_time`, `pickup_gps_time` | `Timestamp – immutable` *(tại thời điểm ghi nhận)* | Dùng làm khóa phụ bậc 1 khi trùng phút; phải qua bước kiểm tra hợp lý (`BP10`). |
| `time_window_start`, `time_window_end` *(và các mốc cập nhật động)* | `Timestamp – mutable` / thuộc tính tham chiếu | Cấm đưa vào làm sự kiện điều phối luồng chính; chỉ lưu ở `Case/Order Table` để đối chiếu SLA. |

### 2.4. Kiến trúc lưu trữ đa bảng (`BP12` — Chương 7, Mục 4.3 & 5)
Tách thành 3 bảng Parquet liên kết qua khóa định danh thay vì gộp phẳng toàn bộ thuộc tính tĩnh:
1. **`Event Table`:** `(event_id, order_id, courier_id, activity, lifecycle, timestamp, sort_rank, is_same_minute_tiebroken)`
2. **`Case / Order Table`:** `(order_id, city_std, region_id, aoi_id, aoi_type, lng, lat, x_3857, y_3857, time_window_start, time_window_end, ds)`
3. **`Spatial Contextual Table`:** Dữ liệu mạng lưới đường `roads.csv` (`EPSG:3857`) liên kết không gian với `Case Table`.

---

## 3. Đặc tả Luồng B: Event Abstraction trên quỹ đạo `traj_20s` (Trùng Khánh)

### 3.1. Nguyên lý thu hẹp khoảng cách độ chi tiết (Granularity Gap)
- **Cơ sở lý thuyết:** Chương 1 (Mục 2), Chương 2 (Mục 5), Chương 6 (Mục 2.1, 3.5, 4.3), Chương 14 (Mục 3).
- Chuỗi ping GPS tần suất 20 giây/lần (`traj_20s`) là dữ liệu cảm biến vật lý quá chi tiết (*fine-grained*). Đưa trực tiếp vào thuật toán Process Discovery sẽ tạo ra mô hình mạng nhện (*spaghetti model*).
- Áp dụng **Phân đoạn quỹ đạo & Gom cụm không gian–thời gian có ngữ cảnh** (*Clustering of Segmented Sensor Data + Sessionization + Domain Knowledge* — Chương 6, Mục 4.3) dựa trên tọa độ mét phẳng nội tại của nhánh Pickle (`x, y` trong `traj_20s` và `poi_lng/poi_lat`, `receipt_lng/receipt_lat` trong `delivery_traj_pkl`).

### 3.2. Quy tắc trích xuất & đặt nhãn sự kiện mức cao (`BP5`, `BP6`, `BP8`, `BP9`, `BP10`)
1. **Đồng bộ đơn vị (`BP6`):** Quy đổi toàn bộ khoảng cách về mét ($\text{m}$) và thời gian về giây ($\text{s}$).
2. **Phát hiện cụm dừng kéo dài (`Dwell_Wait`):**
   - Lọc các đoạn ping liên tiếp có vận tốc tức thời dưới ngưỡng di chuyển ($v \le v_{\max}$, ví dụ $1.0\text{ m/s}$), đồng thời toàn bộ các ping trong đoạn nằm gọn trong bán kính cụm chống nhiễu *GPS jitter* ($R_{\text{dwell}} \approx 15\text{–}20\text{ m}$) với thời lượng dừng tối thiểu $\Delta t \ge 120\text{s}$ (loại bỏ dừng đèn đỏ ngắn).
   - Mỗi cụm hợp lệ tạo thành một *activity instance* với `start_time` (ping đầu cụm) và `end_time` (ping cuối cụm).
3. **Phát hiện tiếp cận điểm giao (`Arrive_Customer_POI`):**
   - Tách thành module độc lập (`BP5`) đối chiếu tọa độ ping/cụm dừng với `(poi_lng, poi_lat)` của các đơn hàng đang nằm trên xe của `postman_id` trong cửa sổ `[receipt_time - 60s, sign_time + 60s]`.
   - Nếu quỹ đạo đi vào bán kính dung sai $R_{\text{poi}}$ quanh `(poi_lng, poi_lat)` gần mốc `sign_time`, gán nhãn `Arrive_Customer_POI`; các cụm dừng kéo dài không gắn với điểm giao hiện tại giữ nhãn `Dwell_Wait`.
4. **Kiểm soát tập nhãn (`BP9`):** Giữ tập nhãn tinh gọn (`Receipt`, `Dwell_Wait`, `Arrive_Customer_POI`, `Sign_Complete`), không nhúng `aoi_id` hay dải vận tốc vào tên nhãn để tránh bùng nổ số lượng nhãn sự kiện.

---

## 4. Đặc tả Luồng B: Event Knowledge Graph (EKG) & Chống sai lệch thống kê

### 4.1. Sai lệch Convergence & Divergence khi làm phẳng (Chương 1, Mục 3; Chương 9, Mục 3.1–3.2)
- **Convergence (Nhân bản sự kiện — Chương 1, Mục 3 / Duplication — Chương 9, Mục 3.2):** Khi một sự kiện quỹ đạo $e$ liên kết với từ 2 đơn hàng trở lên ($|\#_{\text{Order}}(e)| \ge 2$), việc làm phẳng về `Case ID = order_id` sẽ nhân bản $e$ thành nhiều bản sao độc lập, làm thổi phồng tần suất và tổng thời lượng dừng.
- **Divergence (Trộn lẫn thứ tự nhân quả — Chương 1, Mục 3 / Chương 9, Mục 3.2):** Khi gộp sự kiện của nhiều đơn hàng cùng chạy trên một `Courier` vào chuỗi tuyến tính của một `order_id`, các sự kiện giao đơn $O_2$ bị xen vào giữa hành trình của đơn $O_1$, sinh ra quan hệ theo sau trực tiếp (`directly-follows`) giả và vòng lặp giả.

### 4.2. Lược đồ Event Knowledge Graph (Chương 9, Mục 4.1–4.3, Định nghĩa 7–13)
Biểu diễn dưới dạng Labeled Property Graph $G = (N, R, \lambda, \#)$:
- **Tập nút (`Nodes`):**
  - `:Event` ($e \in N^{\text{Event}}$): Các sự kiện `Receipt`, `Dwell_Wait`, `Arrive_Customer_POI`, `Sign_Complete` với thuộc tính bắt buộc `e.act != ⊥`, `e.time != ⊥` (kèm `start_time`, `end_time`, `duration_sec`).
  - `:Entity` ($n \in N^{\text{Entity}}$): Gồm thực thể `Order` (`n.type = "Order"`, khóa `order_id`) và thực thể tác nhân `Courier` (`n.type = "Courier"`, khóa `postman_id`, Chương 9, Mục 6.3).
- **Tập cạnh (`Relationships`):**
  - **Cạnh tương quan `:corr` ($r = (e, n) \in R^{\text{corr}}$):** Nối mỗi nút `:Event` tới đúng 1 nút `Courier` (`postman_id`) và tới toàn bộ các nút `Order` đang đồng thời ở trên xe tại thời điểm diễn ra sự kiện.
  - **Cạnh theo sau trực tiếp cục bộ `:df` ($df = (e_1, e_2) \in R^{\text{df}}$):** Mang thuộc tính `df.ent = n` (`df.type = n.type`), nối hai sự kiện liên tiếp cùng tương quan với thực thể $n$ theo thứ tự thời gian nghiêm ngặt (đã phân giải trùng phút bằng khóa phụ) sao cho không tồn tại sự kiện $e'$ nào của cùng thực thể $n$ nằm xen giữa.

### 4.3. Quy tắc cộng dồn thời gian dừng dùng chung (Chương 9, Mục 5.2)
Đối với nút `Dwell_Wait` dùng chung cho $k \ge 2$ đơn hàng:
1. **Góc nhìn đội xe / tài xế (`Courier`):** Cộng dồn trực tiếp trên các nút `:Event` duy nhất (`COUNT(DISTINCT e)`) dọc theo `df-path` của `Courier` — mỗi lần dừng chỉ tính đúng 1 lần theo thực tế vật lý.
2. **Góc nhìn đơn hàng (`Order` & phân tích trễ dây chuyền):** Giữ nguyên liên kết `:corr` để truy vết nguyên nhân trễ SLA của từng `Order`; khi quy đổi chi phí thời gian dừng về từng đơn hàng, phân bổ theo trọng số $\text{duration\_sec} / k$ để bảo toàn tổng thời gian dừng toàn hệ thống.

---

## 5. Bảy điều kiện tiên quyết (Invariants) bắt buộc kiểm nghiệm trước Process Discovery

1. **Mandatory Attribute Completeness (Chương 1, ĐN 4; Chương 6, Mục 2.1; Chương 9, ĐN 8):** 100% sự kiện ở Luồng A có đủ `order_id`, `activity`, `timestamp`; 100% nút `:Event` ở Luồng B có đủ `act`, `time` và gắn ít nhất 1 cạnh `:corr` tới `:Entity` (không có nút mồ côi).
2. **Strict Partial Order & Time Consistency (Chương 1, ĐN 2):** Quan hệ thứ tự $\prec$ bất phản xạ, bắc cầu, bất đối xứng; không tồn tại cặp sự kiện có $\#\text{time}(e_1) < \#\text{time}(e_2)$ nhưng lại xếp $e_2 \prec e_1$.
3. **Zero Unresolved Same-Timestamp Collisions (Chương 6, Mục 5.1–5.2; Chương 9, ĐN 12; Chương 12, Mục 3.2):** Mọi cặp sự kiện liên tiếp trên cùng một `Case` (Luồng A) hoặc cùng một `df-path` của thực thể $n$ (Luồng B) đều có thứ tự xác định duy nhất qua thời gian hoặc khóa phụ `sort_rank` / `event_id` (không bốc ngẫu nhiên).
4. **Non-Negative Lifecycle Duration (Chương 6, Mục 2.4; Chương 8, Mục 1.4):** Mọi cặp `start`–`complete` (Luồng A) và cụm `Dwell_Wait` (Luồng B) đều thỏa mãn $\#\text{time}(\text{complete}) \ge \#\text{time}(\text{start})$.
5. **Event Count Invariance (Chương 2, Mục 6; Chương 7, Mục 4.3; Chương 9, ĐN 10):** Số lượng nút `:Event` trong EKG khớp 1–1 với số bản ghi sự kiện hợp lệ sau trừu tượng hóa ($|N^{\text{Event}}| = |E|$), không thất thoát và không nhân bản chéo.
6. **Entity-Consistent `df-path` Integrity (Chương 9, ĐN 9 & Bổ đề 1):** Mọi cạnh `:df` có `df.ent = n` đều nối hai nút `:Event` cùng có cạnh `:corr` tới đúng thực thể $n$ đó.
7. **Controlled Activity Vocabulary & Unit Harmonization (`BP6`, `BP9` — Chương 6, Mục 5.1–5.2; Chương 7, Mục 5):** Toàn bộ mốc thời gian đồng nhất múi giờ `CST (UTC+8)` và đơn vị đo; tập nhãn hoạt động `#act(e)` là tập đóng, hữu hạn, không chứa nhãn nhiễu hoặc tham số ngữ cảnh ghép vào tên hoạt động.