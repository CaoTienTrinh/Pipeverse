# Kiểm chứng Khóa Liên kết & Ranh giới Join (Key Validation Audit)

* **Phiên bản:** v1.0 (Gate B — verified)
* **Bằng chứng kiểm toán:** `documents/planning/data/evidence/b3_key_validation.json`
* **Tóm tắt nguyên tắc:** Mọi phép nối bảng ngoài danh sách được xác nhận bên dưới đều bị cấm nhằm tránh trùng khóa giả hoặc sai lệch hệ định danh.

| Phép kiểm tra | Cặp bảng & Khóa đối chiếu | Kết quả định lượng thực nghiệm | Kết luận kỹ thuật |
| :--- | :--- | :--- | :--- |
| **K1 (`order_id`)** | `delivery_all` (`4,514,661` unique) $\leftrightarrow$ `pickup_all` (`6,136,147` unique) | Trùng giả **`4,488,810`** mã `order_id` (`99.43%` tập giao) do đánh số tự tăng độc lập từ 0 ở mỗi bảng. | **Cấm join trên `order_id`** (`false collision`). |
| **K1b (`order_id` chéo nhánh)** | Nhánh CSV (`*_all`) $\leftrightarrow$ Nhánh Pickle (`*_traj_pkl`) | Giao nhau **`0`** mã (`0.00%`). | **Cô lập hoàn toàn** (ID số nguyên vs. MD5 32 ký tự). |
| **K2a (Shipper nội bộ CSV)** | `delivery_all.courier_id` (`4,877`) $\leftrightarrow$ `pickup_all.courier_id` (`16,059`) | Giao nhau **`4,874`** shipper (`99.94%` shipper giao có kiêm lấy hàng). | **Hợp lệ** để tổng hợp tải ca theo khóa `(courier_id, ds)` hoặc đối chiếu tập tồn đọng xuyên ngày. |
| **K2b (Shipper chéo nhánh)** | `*_all.courier_id` $\leftrightarrow$ `traj_20s.postman_id` (`2,076`) | Giao nhau **`0`** mã (`0.00%`). | **Cấm nối chéo** giữa hai nhánh dữ liệu. |
| **K2c (Shipper nội bộ Pickle)** | `delivery_traj_pkl.delivery_user_id` (`2,079`) $\leftrightarrow$ `traj_20s.postman_id` (`2,076`) | Khớp **`860 / 2,079` shipper (`41.37%`)**; khớp theo cặp `(user_id, ds)` đạt **`251,625 / 934,299` dòng (`26.93%`)**. | **Join bán phần** trên `(delivery_user_id, ds) == (postman_id, ds)`. |
| **K2d (Shipper lấy Pickle)** | `pickup_traj_pkl.delivery_user_id` (`10,484`) $\leftrightarrow$ `traj_20s.postman_id` (`2,076`) | Khớp **`1,136 / 10,484` shipper (`10.84%`)**; khớp theo cặp `(user_id, ds)` đạt **`210,423 / 1,123,309` dòng (`18.73%`)**. | **Join bán phần** trên `(delivery_user_id, ds) == (postman_id, ds)`. |
| **K3 (Vùng quản lý)** | `*_all.region_id` $\leftrightarrow$ `*_traj_pkl.from_dipan_id` | Giao nhau **`0`** mã (`0.00%`). | **Không nối được** (ID vùng số nguyên vs. MD5). |
| **K4 (Cụm điểm đến `aoi_id`)** | `delivery_all.aoi_id` (`60,150`) $\leftrightarrow$ `pickup_all.aoi_id` (`24,536`) | Giao nhau **`24,536`** cụm (`100%` cụm lấy hàng đều nằm trong tập cụm giao hàng); chéo sang Pickle = **`0`**. | **Hợp lệ nội bộ CSV** để đối chiếu mật độ vùng `(aoi_id, ds)`. |
| **K5 (Thành phố `city_std`)** | `city`, `from_city_name` $\rightarrow$ `city_std` | Ánh xạ sạch 100% về 5 nhãn: `Chongqing`, `Hangzhou`, `Shanghai`, `Yantai`, `Jilin` (`0` nhãn `UNMAPPED`). | **Chuẩn hóa hoàn tất** cho cả 6 bảng (riêng `traj_20s` có `247,810` ping không thuộc user nào trong `*_traj_pkl`). |
| **K6 (Tính duy nhất khóa chính)** | Khóa `(order_id, ds)` nội bộ từng bảng đơn hàng | `delivery_all`: `True`, `pickup_all`: `True`, `delivery_traj_pkl`: `True`, `pickup_traj_pkl`: `True`. | **Xác nhận `1 dòng = 1 đơn hàng`** trên cả 4 bảng sự kiện. |