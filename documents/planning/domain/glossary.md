# Từ điển Thuật ngữ Nghiệp vụ, Dữ liệu & Process Mining (Stage A1)

- **Phiên bản:** v2.2 (Content-Audited — Deduplicated & Neutral Wording)
- **Tài liệu tham chiếu:** *Process Mining Handbook* (Chương 1, 2, 6, 7, 8, 9, 12, 14; Best Practices `BP5–BP12`); tài liệu nguồn dự án `lade-ai-engine` (`README.md` & `architecture-spec.md`).
- **Nguyên tắc:** Không lặp lại thuật ngữ giữa các mục; dùng ngôn ngữ trung tính cho các mốc ghi nhận trên hệ thống (không quy chụp thao tác bấm nút thủ công) và gắn cờ rõ trạng thái `verified` / `unverified` / `configurable & unverified — pending Gate C/D`.

## 1. Khái niệm Hình thức Process Mining (Áp dụng cho LaDe)

| Thuật ngữ | Ký hiệu / Trường dữ liệu | Định nghĩa hình thức theo *Process Mining Handbook* | Trạng thái |
| :--- | :--- | :--- | :--- |
| **Event Log** | $L = (E, \#, \prec)$ | Tập sự kiện nguyên tử $E \subseteq U_{\text{ev}}$ kèm hàm ánh xạ thuộc tính $\# : E \to U_{\text{map}}$ và thứ tự bộ phận nghiêm ngặt $\prec$. | `verified: yes` |
| **Case Notion (Khái niệm Ca)** | `order_id` hoặc `(courier_id, ds)` hoặc `ENT` | Tiêu chí định danh gom nhóm các sự kiện thuộc cùng một phiên thực thi quy trình (*process instance*). Trong LaDe đa thực thể, Case Notion thay đổi theo góc nhìn làm phẳng (*flattening*) hoặc chuyển sang tập thực thể `ENT` trong mô hình `EKG`. | `verified: yes` |
| **Event (Sự kiện nguyên tử)** | $e \in E \subseteq U_{\text{ev}}$ | Một bản ghi quan sát bất biến tại một thời điểm xác định. Sau thao tác xoay bảng (*unpivot*), mỗi mốc thời gian trở thành một sự kiện nguyên tử kèm hàm ánh xạ thuộc tính $\#$. | `verified: yes` |
| **Activity & Vòng đời XES** | $\#_{\text{act}}(e) \in U_{\text{act}}$, $\#_{\text{type}}(e) \in \{\text{start}, \text{complete}\}$ | Nhãn hoạt động thuộc tập nhãn đóng hữu hạn (`Delivery`, `Pickup`, `Receipt`, `Dwell_Wait`, `Arrive_Customer_POI`, `Sign_Complete`), đi kèm thuộc tính vòng đời XES để tách bạch *Service Time* và *Waiting Time*. | `verified: yes` |
| **Immutable vs. Mutable Timestamps** | `accept_time`, `delivery_time` vs. `time_window_start/end` | Phân biệt dấu thời gian ghi nhận bất biến dùng cho luồng điều khiển chính (`Timestamp – immutable`) với các mốc khung giờ hẹn/tham chiếu (`Timestamp – mutable`, cấm đưa vào làm sự kiện điều phối luồng chính). | `verified: yes` |
| **Event Abstraction (Trừu tượng hóa sự kiện)** | `traj_20s` $\rightarrow$ `Dwell_Wait`, `Arrive_Customer_POI` | Ánh xạ chuỗi quan sát tần suất cao (`traj_20s`) thành sự kiện mức cao đóng, hữu hạn qua phân đoạn quỹ đạo và gom cụm không gian–thời gian có ngữ cảnh, tránh mô hình mạng nhện (*spaghetti model*) và không ghép ID/ngưỡng/vận tốc vào tên nhãn. | `verified: yes` |
| **Event Knowledge Graph (EKG)** | $G = (N, R, \lambda, \#)$ | Đồ thị thuộc tính có nhãn biểu diễn dữ liệu đa đối tượng (`Order`, `Courier`) qua nút `:Event` (`e.act`, `e.time`), nút `:Entity`, cạnh tương quan `:corr` và cạnh theo sau trực tiếp cục bộ `:df` (`df.ent = n`). | `verified: yes` |
| **Convergence & Divergence** | Lỗi nhân bản & trộn thứ tự | Hai sai lệch khi làm phẳng dữ liệu đa thực thể: *Convergence* nhân bản sự kiện dùng chung cho $k \ge 2$ đơn; *Divergence* trộn lẫn thứ tự nhân quả giữa các đơn chạy đồng thời trên cùng một shipper. | `verified: yes` |
| **Tie-Breaking Hierarchy** | `timestamp` $\rightarrow$ `*_gps_time` $\rightarrow$ `sort_rank` | Thứ tự phá vỡ thế hòa khi mốc thời gian bị làm tròn xuống phút (`:00`): (1) dấu thời gian chuẩn hóa $\rightarrow$ (2) dấu thời gian GPS tương ứng nếu hợp lệ và nằm trong ngưỡng độ lệch cho phép (`configurable & unverified — pending Gate C/D`) $\rightarrow$ (3) trường thứ tự cưỡng bức (`sort_rank`: `start = 1`, `complete = 2`), kèm cờ `is_same_minute_tiebroken`. | `verified: yes (rule)` / `configurable & unverified — pending Gate C/D (threshold)` |

## 2. Thực thể, Định danh & Mốc Ghi nhận LaDe

| Thuật ngữ | Cột / Ký hiệu đại diện | Định nghĩa & Quy tắc sử dụng | Trạng thái |
| :--- | :--- | :--- | :--- |
| **Đơn hàng (Order / Waybill)** | `order_id` | Mã định danh đơn hàng tự tăng độc lập theo từng bảng; không có thiết bị GPS riêng. | `verified: yes` |
| **Shipper (Courier / Postman)** | `courier_id`, `delivery_user_id`, `postman_id` | Định danh tác nhân thực thi (`courier_id` số nguyên trên nhánh CSV; `delivery_user_id` và `postman_id` dạng MD5 32 ký tự trên nhánh Pickle). | `verified: yes` |
| **Cụm khu vực, Vùng & Đoạn đường** | `aoi_id`, `aoi_type`, `typecode`, `region_id`, `from_dipan_id`, `osm_id`, `city_std` | Cụm điểm đến/khu vực, loại hình, vùng quản lý/điều phối, đoạn đường OSM và thành phố chuẩn (`Chongqing`, `Hangzhou`, `Shanghai`, `Yantai`, `Jilin`). | `verified: yes` |
| **Mốc ghi nhận trên hệ thống** | `accept_time`, `delivery_time`, `pickup_time`, `receipt_time`, `sign_time`, `got_time` | Mô tả trung tính là mốc thời gian ghi nhận trên hệ thống quản lý đơn hàng (không suy diễn cứng là thao tác bấm nút thủ công của shipper). | `schema: verified` / `flow: unverified` |
| **Khung giờ hẹn & Trục ngày** | `time_window_start`, `time_window_end`, `book_start_time`, `expect_got_time`, `ds` | Khung giờ ràng buộc chỉ có ở chiều lấy hàng (`pickup_*`); `ds` là trục ngày phân vùng (`501–1031` trên CSV; `321–420` trên Pickle). | `schema: verified` / `rule: unverified (rollover)` |

## 3. Hệ quy chiếu Không gian, Hiện tượng Phân tích & Độ đo Tham chiếu

| Thuật ngữ | Cột / Ký hiệu đại diện | Định nghĩa & Quy tắc sử dụng | Trạng thái |
| :--- | :--- | :--- | :--- |
| **Ba hệ quy chiếu tọa độ** | `WGS84` $\rightarrow$ `EPSG:3857`; `EPSG:3857`; mét phẳng ẩn danh | Nhánh CSV (`WGS84 -> EPSG:3857`), hạ tầng `roads.csv` (`EPSG:3857`), và nhánh Pickle (hệ mét phẳng ẩn danh nội tại). | `verified: yes` |
| **Cờ thuộc tính đường bộ** | `has_name`, `has_ref`, `bridge`, `tunnel`, `oneway` | Các biến đặc trưng cấu trúc đoạn đường trích xuất từ `roads.csv` (`has_name`, `has_ref` thay cho chuỗi văn bản gốc để tiết kiệm bộ nhớ). | `verified: yes` |
| **Độ trễ đồng bộ GPS (`gps_lag`)** | `*_gps_time - *_time` | Chênh lệch thời gian giữa mốc chốt GPS của thiết bị và mốc ghi nhận sự kiện trên hệ thống quản lý. | `configurable & unverified — pending Gate C/D` |
| **Sai lệch tiếp cận mục tiêu (`Gate/Post offset`)** | Khoảng cách giữa tọa độ ghi nhận hoàn tất và tọa độ mục tiêu vượt `R_prior` | Hiện tượng mốc tọa độ hoàn tất lệch khỏi tâm tọa độ đích (`11.77%` đơn giao tại Trùng Khánh vượt `R_prior`, trung vị lệch `815–1,011 m`). | `verified: yes (Chongqing)` |
| **Bán kính chuẩn AOI (`R_prior`)** | Bán kính đặc trưng theo `aoi_id` | Ngưỡng phân bố khoảng cách hoàn tất thực nghiệm của từng cụm `aoi_id`. | `configurable & unverified — pending Gate C/D` |
| **Điểm tập kết ẩn (`Latent Hubs`)** | Cụm ping đầu ngày & cụm `accept_gps` | Các cụm mật độ cao phản ánh điểm xuất phát hoặc trung chuyển chưa được công bố sẵn. | `configurable & unverified — pending Gate C/D` |
| **Đơn vắt qua ngày (`Rollover`)** | Mốc hoàn tất sang ngày `ds + 1` hoặc nhiều ngày sau | Trường hợp đơn ghi nhận ở ngày `ds` nhưng hoàn tất sang ngày hôm sau hoặc nhiều ngày sau (ví dụ `ds=406` nhận `04-06` ghi nhận `04-19`). | `configurable & unverified — pending Gate C/D` |
| **Ghi nhận hàng loạt (`Batching`)** | Nhiều `order_id` cùng cụm ghi nhận hoàn tất sát nhau | Trường hợp nhiều đơn tại cùng khu vực được hệ thống ghi nhận hoàn tất liên tiếp trong khoảng thời gian ngắn (ngưỡng tham chiếu `Δt <= 5s`). | `configurable & unverified — pending Gate C/D` |
| **Chuỗi ghé điểm thực tế & ETA phân rã** | `Actual Visit Sequence`, `Travel Time + Service Dwell Time` | Chuỗi điểm dừng tái tạo từ `traj_20s` trên `EKG` và tổng thời gian phân tách phần di chuyển với phần dừng tại điểm đến. | `verified: yes (definition)` / `pending Gate C/D` |
| **Độ đo tham chiếu ứng viên (`A4`)** | `HR@3`, `KRC`, `LSD`, `MAE`, `RMSE`, `ACC@30` | Các độ đo tham chiếu gắn với danh sách bài toán ứng viên mở `A4` (`HR@3`, `KRC`, `LSD` cho thứ tự dừng; `MAE`, `RMSE`, `ACC@30` cho thời gian hoàn tất), chưa phải cam kết KPI chốt hạ. | `verified: yes (definition)` |