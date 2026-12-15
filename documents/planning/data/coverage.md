# Ma trận Độ phủ Dữ liệu & Đối chiếu Sẵn sàng `A4` (Stage B4)

* **Ghi nhận số dòng `traj_20s` (`51,122,257` dòng gốc):** Tài liệu ghi nhận hai mức lọc đã từng xuất hiện — lọc loại `(0, 0)` giữ `51,122,253` ping, còn bộ lọc chuẩn hóa `(lat > 1000.0) & (lng > 1000.0)` giữ `50,874,443` ping (`99.52%`, loại `247,814` dòng); cần đối chiếu log thực thi để chốt một con số thống nhất tuyệt đối.
* **Độ phủ theo nguồn & thành phố (`city_std`):** Bao gồm đủ các lát cắt của `delivery_all` (`4,514,661` dòng, `Jilin` thiếu 21 ngày giao), `pickup_all` (`6,136,147` dòng, `Shanghai` thiếu 7 ngày lấy), `delivery_traj_pkl` (`934,299` dòng, chỉ 3 thành phố `CQ`, `HZ`, `SH`), `pickup_traj_pkl` (`1,123,309` dòng, đủ 5 thành phố), `traj_20s` (gồm `UNMAPPED_IN_PKL: 247,810` ping và `MULTI_CITY:CQ|HZ: 188` ping), và `roads.csv` (`531,280` đoạn đường; `maxspeed` khuyết `98.7%` dưới dạng `'0'`/`NaN`).
* **Đối chiếu sẵn sàng bài toán ứng viên `A4`:** `T1A`, `T2A`, `T3` có phạm vi 4–5 thành phố trên nhánh CSV (quy mô chênh lệch lớn giữa các thành phố); `T1B`, `T2B` chỉ có trên nhánh Pickle và tập giao thoa (`26.93%` giao, `18.73%` lấy; `delivery_traj_pkl` chỉ có 3 thành phố); `T4` có cả `AOI Offset` (CSV + `roads`) và `Latent Hub` (`traj_20s`, nổi bật tại `Chongqing`).

## 1. Ma trận độ phủ theo Nguồn × Thành phố (`city_std`)

| Nguồn bảng | Thành phố (`city_std`) | Số dòng | Số ngày `ds` | Khoảng `ds` | Khớp `traj_20s` `(id, ds)` | Các cột có tỷ lệ khuyết (`NaN %`) đáng chú ý |
| :--- | :--- | ---: | :---: | :---: | :---: | :--- |
| **`delivery_all`** | Chongqing | 931,351 | 184 | `501`–`1031` | — | Không khuyết cột nào (`0%`) |
| **`delivery_all`** | Hangzhou | 1,861,600 | 184 | `501`–`1031` | — | Không khuyết cột nào (`0%`) |
| **`delivery_all`** | Shanghai | 1,483,864 | 184 | `501`–`1031` | — | Không khuyết cột nào (`0%`) |
| **`delivery_all`** | Yantai | 206,431 | 184 | `501`–`1031` | — | `accept_gps_lng/lat`: `1.17%` |
| **`delivery_all`** | Jilin | 31,415 | **163** | `512`–`1028` | — | `accept_gps_lng/lat`: `3.04%` *(thiếu 21 ngày so với 4 TP kia)* |
| **`pickup_all`** | Chongqing | 1,172,703 | 184 | `501`–`1031` | — | `pickup_gps_*`: `27.52%`; `accept_gps_*`: `46.67%` |
| **`pickup_all`** | Hangzhou | 2,130,456 | 184 | `501`–`1031` | — | `pickup_gps_*`: `35.06%`; `accept_gps_*`: `51.01%` |
| **`pickup_all`** | Shanghai | 1,424,406 | **177** | `503`–`1031` | — | `pickup_gps_*`: `30.98%`; `accept_gps_*`: `45.94%` *(thiếu 7 ngày)* |
| **`pickup_all`** | Yantai | 1,146,781 | 184 | `501`–`1031` | — | `pickup_gps_*`: `20.90%`; `accept_gps_*`: `35.93%` |
| **`pickup_all`** | Jilin | 261,801 | 184 | `501`–`1031` | — | `pickup_gps_*`: `16.06%`; `accept_gps_*`: `31.26%` |
| **`delivery_traj_pkl`** | Chongqing | 239,532 | 31 | `321`–`420` | `65,940` (`27.53%`) | `sign_lng/lat`: `100.0%`; `typecode`: `0.11%` |
| **`delivery_traj_pkl`** | Hangzhou | 373,995 | 31 | `321`–`420` | `104,171` (`27.85%`) | `sign_lng/lat`: `100.0%`; `typecode`: `0.24%` |
| **`delivery_traj_pkl`** | Shanghai | 320,772 | 31 | `321`–`420` | `81,514` (`25.41%`) | `sign_lng/lat`: `100.0%`; `typecode`: `0.02%` |
| **`delivery_traj_pkl`** | Yantai / Jilin | **0** | 0 | — | — | **Không tồn tại dữ liệu giao hàng trong nhánh Pickle** |
| **`pickup_traj_pkl`** | Chongqing | 237,840 | 31 | `321`–`420` | `56,921` (`23.93%`) | `got_gps_*`: `85.27%`; `accept_gps_lng/lat`: `100.0%`; `accept_gps_time`: `97.06%` |
| **`pickup_traj_pkl`** | Hangzhou | 403,841 | 31 | `321`–`420` | `66,033` (`16.35%`) | `got_gps_*`: `88.22%`; `accept_gps_lng/lat`: `100.0%`; `accept_gps_time`: `98.38%` |
| **`pickup_traj_pkl`** | Shanghai | 296,972 | 31 | `321`–`420` | `34,632` (`11.66%`) | `got_gps_*`: `92.00%`; `accept_gps_lng/lat`: `100.0%`; `accept_gps_time`: `98.67%` |
| **`pickup_traj_pkl`** | Yantai | 166,023 | 31 | `321`–`420` | `39,740` (`23.94%`) | `got_gps_*`: `83.75%`; `accept_gps_lng/lat`: `100.0%`; `accept_gps_time`: `97.08%` |
| **`pickup_traj_pkl`** | Jilin | 18,633 | 31 | `321`–`420` | `13,097` (`70.29%`) | `got_gps_*`: `49.80%`; `accept_gps_lng/lat`: `100.0%`; `accept_gps_time`: `92.12%` |
| **`traj_20s`** | Hangzhou | 17,947,026 | 31 | `321`–`420` | — | `0%` null (cần lọc nhiễu tọa độ `(0, 0)`) |
| **`traj_20s`** | Chongqing | 13,666,626 | 31 | `321`–`420` | — | `0%` null |
| **`traj_20s`** | Shanghai | 9,794,533 | 31 | `321`–`420` | — | `0%` null |
| **`traj_20s`** | Yantai | 6,606,410 | 31 | `321`–`420` | — | `0%` null *(chỉ gắn với shipper lấy hàng)* |
| **`traj_20s`** | Jilin | 2,859,664 | 31 | `321`–`420` | — | `0%` null *(chỉ gắn với shipper lấy hàng)* |
| **`traj_20s`** | `UNMAPPED_IN_PKL` | 247,810 | 30 | `321`–`420` | — | Ping của `postman_id` không xuất hiện trong `*_traj_pkl` |
| **`traj_20s`** | `MULTI_CITY:CQ\|HZ` | 188 | 3 | `405`–`419` | — | Shipper xuất hiện ở cả Trùng Khánh và Hàng Châu |
| **`roads`** | 5 thành phố | 531,280 | — | Tĩnh | — | `CQ`: `121,976`; `HZ`: `97,881`; `SH`: `163,237`; `YT`: `128,098`; `JL`: `20,088`. Lưu ý: `maxspeed` mã hóa khuyết bằng chuỗi `'0'` (`~98.7%`). |

## 2. Đối chiếu Mức độ Sẵn sàng cho Các Bài toán Ứng viên (`A4`)

| Mã bài toán (`A4`) | Phạm vi thành phố đủ điều kiện | Đánh giá độ phủ & Rủi ro dữ liệu |
| :--- | :--- | :--- |
| **T1A & T2A** *(Nhánh CSV toàn cảnh)* | **4–5 thành phố** (ưu tiên `Chongqing`, `Hangzhou`, `Shanghai`, `Yantai`; `Jilin` thiếu 21 ngày giao và mẫu nhỏ) | Đủ `184` ngày; chiều giao gần như không khuyết GPS (`0%` ở CQ/HZ/SH), chiều lấy khuyết `16%–35%` `pickup_gps_*`. |
| **T1B & T2B** *(Nhánh Pickle quỹ đạo)* | **Chỉ 3 thành phố** (`Chongqing`, `Hangzhou`, `Shanghai`) cho chiều giao; `Yantai` và `Jilin` thiếu `delivery_traj_pkl` | Độ phủ khớp `(user_id, ds)` ở chiều giao chỉ đạt **`25.41%`–`27.85%`** (khoảng `65.9k` đơn tại Trùng Khánh) $\rightarrow$ đủ mẫu cho nghiên cứu sâu nhưng cần ghi nhận rõ giới hạn chọn mẫu (*selection bias*). |
| **T3** *(Rollover & Pickup SLA Risk)* | **Cả 5 thành phố** trên Nhánh CSV (`10.65M` đơn tổng cộng) | Đầy đủ `accept_time`, `delivery_time`/`pickup_time`, `time_window_start/end` và `ds` trên toàn bộ bảng. |
| **T4** *(Latent Hub & AOI Offset)* | **Cả 5 thành phố** cho `AOI Offset` (CSV + `roads`); **3–5 thành phố** cho `Latent Hub` (`traj_20s`) | Tại Trùng Khánh (`Chongqing`), có đồng thời `931,351` đơn giao CSV (`0%` null GPS), `121,976` đoạn đường `roads` và `13.67M` ping `traj_20s` (`65,940` đơn giao khớp quỹ đạo). |