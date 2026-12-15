# Góc nhìn Bài toán Phân tích & Dự báo (Analytical & Modeling Perspectives — Stage A3)

* **Phiên bản:** v2.1 (Content-Audited — Restored & Harmonized with Process Mining)
* **Phạm vi & Bản chất dữ liệu:** LaDe là tập dữ liệu hậu kiểm trích xuất từ hệ thống quản lý sau khi đơn hàng kết thúc. Bảng dưới đây trình bày 3 góc nhìn bài toán quyết định làm căn cứ phân tích trước khi chốt bài toán cụ thể ở Gate C–D.

| Góc nhìn bài toán | Nhịp kích hoạt (`Cadence`) | Đầu vào & Giới hạn quan sát | Hệ quả nếu dự đoán/đánh giá sai |
| :--- | :--- | :--- | :--- |
| **1. Dự báo cam kết đơn hàng** *(Customer / Order ETA Perspective)* | Theo từng đơn tại mốc ghi nhận đầu (`per order`) | Nhánh A trên 5 TP; Nhánh B chỉ trên tập giao thoa; mốc ghi nhận thời gian có thể chịu ảnh hưởng độ trễ đồng bộ hoặc xác nhận hàng loạt. | Cam kết sai thời gian hoàn tất; bỏ lỡ cảnh báo đơn trễ khung giờ hẹn lấy hàng hoặc lệch sang ngày khác. |
| **2. Tối ưu thứ tự phục vụ ca** *(Courier Shift Sequencing Perspective)* | Theo từng bước trên rổ đơn mở trong ca (`per step / per shift`) | Nhánh A thiếu GPS trung gian; Nhánh B có quan hệ nhiều–nhiều với tập đơn đang mở $O_{\text{active}}(t)$ và không ghép được `roads.csv`. | Tăng quãng đường di chuyển dư thừa và nguy cơ trễ hạn lấy/giao trong ca. |
| **3. Kiểm toán năng lực & hạ tầng vùng** *(Offline Operational Analytics)* | Phân tích lô ngoại tuyến (`offline batch`) theo `ds`, `aoi_id`, `city_std` | Lọc thuần theo `ds` có thể thiếu đơn hoàn tất sang ngày khác; quy mô giữa các thành phố chênh lệch lớn. | Đánh giá lệch năng lực ca hoặc độ lệch tiếp cận (`Gate/Post offset`) ở từng khu vực. |