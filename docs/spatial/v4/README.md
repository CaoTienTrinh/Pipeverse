# VASHA Express · MAP-01 V4

Bàn giao ngày 14/12/2026. Chạy `python3 frontend/serve.py` từ gốc Pipeverse-Frontend và mở [đăng nhập](http://127.0.0.1:3000/login) → Bản đồ 3D. Cần Chrome hỗ trợ WebGL 2, Internet cho OpenFreeMap và dịch vụ DE cho số liệu. Xem [môi trường và cách chạy DE](../../../frontend/README.md).

## Chẩn đoán và thay đổi

| Hiện tượng | Bằng chứng | Cách xử lý |
|---|---|---|
| Báo lỗi Silver | Chrome nhận 404 với map-tasks ở cổng 3000 khi chọn Jilin và Chongqing. Cùng yêu cầu đến 3010 trả 200. Tiến trình cổng 3000 chạy từ trước khi có route mới. Truy vấn trực tiếp kho trả dữ liệu. | Khởi động lại đúng frontend cổng 3000, kiểm tra lại 200. Cổng xem trước 3010 cũng đã được nạp lại. Không đổi schema hoặc sửa dữ liệu nguồn. |
| Chuyển nhanh có lúc trả 502 | Sáu truy vấn đồng thời trực tiếp đến API DE có bốn phản hồi HTTP 400 báo không mở được cùng tệp với cấu hình kết nối khác nhau. DE gọi init_warehouse rồi mở DuckDB read_only. Proxy cũ chuyển lỗi thành 502. | Khóa truy vấn /warehouse/sql trong mỗi tiến trình, hủy yêu cầu cũ và kiểm tra phiên bản trước khi ghi state. Thử lại sáu yêu cầu song song qua 3000 đều có dữ liệu. Các tiến trình độc lập hoặc job DE bên ngoài vẫn có thể tranh chấp kết nối. |
| Camera quá xa | Từ zoom 2, tâm thử 92°Đ, 53°B, chọn Chongqing khi API lỗi cho tâm đúng 106,55°Đ, 29,56°B nhưng vẫn zoom 2, pitch 0°, bearing −22°. Mã cũ chỉ đặt center, reset phụ thuộc có bản ghi. Không thấy bằng chứng đảo kinh và vĩ độ. Không thể truy nguyên thao tác trước ảnh gốc. | Tách fitBounds khỏi kết quả truy vấn. L1 fit các tâm WGS84, pitch và bearing bằng 0. Khi khám phá, dùng khung điểm hợp lệ và tâm tham chiếu, dự phòng bằng khung kiểm tra của DE. Xoay, phóng và thu vẫn hoạt động khi thiếu dữ liệu. |
| KPI 0 giả và Inspector treo | Mã cũ lọc mảng rỗng ngay khi gửi yêu cầu, khi lỗi chỉ thay thông báo. | Khi đang tải, lỗi và trống dùng dấu gạch ngang, ghi trạng thái trên Inspector. Có nút thử lại khi lỗi. Số 0 chỉ được dùng cho phép đếm hợp lệ. |

Đã kiểm tra log container de-fastapi. Phần log truy xuất không có bản ghi chi tiết tương ứng. Chẩn đoán dựa trên phản hồi HTTP, Console, truy vấn và mã DE. Không gán 404 cho lỗi kho dữ liệu.

## Số liệu đối chiếu

Ngày mặc định lấy từ truy vấn xếp theo số thành phố có bản ghi hợp lệ, tiếp theo là số tác vụ rồi ngày mới hơn. Với kho mẫu đang chạy, kết quả là 16/10/2021. Đây là ngày lịch sử, không phải thời gian thực.

| Thành phố | Tác vụ | Nhóm tài xế | Lấy | Giao |
|---|---:|---:|---:|---:|
| Chongqing | 1.885 | 135 | 725 | 1.160 |
| Hangzhou | 1.468 | 74 | 716 | 752 |
| Jilin | 676 | 65 | 648 | 28 |
| Shanghai | 1.828 | 82 | 851 | 977 |
| Yantai | 1.263 | 100 | 686 | 577 |
| **Tổng** | **7.120** | **456** | **3.626** | **3.494** |

Số nhóm là COUNT DISTINCT courier_key theo thành phố và nghiệp vụ. Chỉ số tác vụ mỗi nhóm là phép chia trên cùng phạm vi. Không suy ra người phân biệt, đơn hoàn chỉnh hoặc hiệu suất. Kiểm tra độc lập theo accept_dt trong DuckDB từ 08 đến 10/06/2021, lấy hàng trước 13 giờ mỗi ngày, khớp API với 8.422 tác vụ và 308 nhóm.

## Kiến trúc và tương tác

Một MapLibre GL JS dùng chung bộ lọc, Inspector, timeline, danh sách lớp và lựa chọn. Không thêm thư viện. Thời gian chuyển cảnh tối đa 550 ms cho chuyển cấp chính, bỏ chuyển động khi bật giảm chuyển động.

- L1 hiển thị cột lăng trụ CSS 3D neo vào MapLibre Marker. Chiều cao trên màn hình tỷ lệ tuyến tính với chỉ số, dùng chung cực đại. Cột không phải độ cao địa hình. Teal không biểu diễn rủi ro. Chọn tối đa bốn thành phố, nhấn Khám phá thành phố để chuyển cấp. Bộ chọn thành phố hoặc tìm kiếm đi trực tiếp vào L2.
- L2 giới hạn zoom khởi tạo ở 11,5 hoặc thấp hơn để chứa khung dữ liệu. MapLibre gom cụm ở bán kính 36 px. Điểm cá thể, đường chi tiết và công trình tạm ẩn. Lớp mật độ dùng lục giác địa phương 95 m.
- L3 vào từ zoom 12,35 và trở lại L2 dưới 12. Công trình vào từ 13,25, tắt dưới 13 theo mức chi tiết nguồn. Bấm cụm để phóng, chọn ô hoặc khoanh vùng để phân tích.
- L4 vào từ 15,2 và trở lại L3 dưới 14,7. Tạm ẩn cột lục giác để đọc đường, điểm và công trình. Các ngưỡng phân tách cụm tới zoom 14 và mức điểm chi tiết của bản trước. Trạng thái bật lớp của người dùng vẫn còn khi quay lại.
- L5 ưu tiên tài xế hoặc tác vụ được chọn. Vị trí lịch sử, trình tự và đường A* giữ các giới hạn của [phiên bản trước](../README.md). Không định tuyến giữa các thành phố.
- Breadcrumb và Toàn cảnh giữ khoảng ngày, nghiệp vụ và giờ. Trong Cài đặt bản đồ có thể lưu và mở góc nhìn theo tài khoản demo và thành phố trên trình duyệt. Lưu thủ công không thay đổi mặc định L1.

## Hợp đồng dữ liệu và giới hạn

Các route GET dưới /api/logistics/ do serve.py phục vụ. Dịch vụ DE ở 127.0.0.1 cổng 8080 nhận câu SELECT cố định qua POST /warehouse/sql. Không nhận SQL do trình duyệt gửi.

| Route | Nội dung |
|---|---|
| map-geography | Đọc độc lập tâm địa lý của dự án và khung kiểm tra WGS84 từ silver_logistics.py. Đây là phạm vi tham chiếu, không phải địa giới hành chính. |
| map-overview | Lấy danh sách thành phố thực từ silver.unified_tasks trong phạm vi tham chiếu được cấu hình. LEFT JOIN số liệu để phân biệt thiếu dữ liệu với 0. Trả tasks, groups_count, pickup, delivery, days và giới hạn tọa độ. |
| map-tasks | Giữ API lịch khi chỉ truyền city. Khi có day, trả tối đa 5.000 dòng theo giờ nhận và tổng số dòng. |
| map-pipeline | Giữ nguyên lịch sử Prefect cổng 4200. Chưa có khóa liên kết bản ghi với run cụ thể. |

Bộ lọc day và end tính cả hai đầu. hour từ 1 đến 24 là mốc loại trừ theo giờ nhận mỗi ngày. task_type nhận all, pickup hoặc delivery. Nguồn LaDe Silver dùng event_date, hour_of_day, task_type, courier_key, city, lat, lng, is_valid_coord. Chi tiết thêm order_id, region_id, accept_dt, finish_dt, is_valid_duration. Không tự đổi múi giờ. Nguồn duy nhất được gắn nhãn, chưa có bộ chuyển sang nguồn mô phỏng.

L1 không lấy mẫu thêm trên Silver. L2–L5 ghi rõ dữ liệu một phần nếu vượt 5.000 dòng, kể cả cụm và thống kê đang xem. Ví dụ Shanghai tháng 06/2021 có 32.489 tác vụ. Không cache số liệu nghiệp vụ nên không có số liệu cũ được dùng lại khi lỗi. Dữ liệu nền, tâm địa lý và khung nhìn được tách riêng. Thành phố mới ngoài danh mục tham chiếu cần được bổ sung tọa độ đã kiểm tra.

**Giới hạn bảo mật**. VASHA_MAP_CITIES nhận danh sách tên cách nhau bằng dấu phẩy để thu hẹp phạm vi ba API bản đồ của cả tiến trình. Không tin role do client truyền. Tài khoản VashaAccounts vẫn là demo phía trình duyệt. Không có xác thực hoặc ACL theo từng tài khoản trên máy chủ. Các API phân tích cũ không áp dụng biến này. Chỉ dùng cục bộ với dữ liệu thử. Không triển khai ra mạng doanh nghiệp trước khi có phân quyền tập trung.

## Kiểm thử và ảnh trình duyệt

Chrome qua Playwright, tài khoản tạm trong hai ngữ cảnh độc lập. Chạy từ frontend với Playwright có trong môi trường kiểm thử. `node tests/spatial.cjs admin` và `node tests/spatial.cjs user` đều trả mã 0 trên cổng 3000. Đặt CAPTURE bằng đường dẫn thư mục có sẵn để chụp ảnh. Các phản hồi 503 và danh sách trống do kiểm thử chủ động chặn, không ghi vào kho.

| Mã | Kết quả và bằng chứng |
|---|---|
| TC-01 | Đạt. [L1](01-overview.png) hiển thị năm thành phố. Không phát sinh request map-tasks trước khi khám phá. Zoom 4,03 ở kích thước 1440 × 900. |
| TC-02 | Đạt với số liệu mẫu và bộ lọc được đối chiếu ở trên. Kiểm tra cả chuyển chỉ số, giới hạn so sánh bốn thành phố và trạng thái một phần. |
| TC-03 | Đạt. [Chọn Yantai](02-selected.png) không thay đổi tâm hoặc zoom. |
| TC-04 | Đạt. [L2](03-city.png) có 1.263 tác vụ tại Yantai, zoom 8,08. |
| TC-05 | Đạt trong kịch bản [L3](04-area.png), [L4](05-street.png), [L5](06-entity.png). Sau khi vào L4, giảm zoom về 14,9 vẫn ở L4. Kiểm tra cùng đối tượng MapLibre xuyên suốt. |
| TC-06 | Đạt. Trở về L1 giữ ngày và bộ lọc giao hàng với 3.494 tác vụ. |
| TC-07 | Đạt. [Lỗi API](07-error.png) giữ nền và điểm thành phố, ba KPI hiển thị dấu gạch ngang. Chọn Chongqing trong lúc lỗi đưa camera từ zoom 2 về 7,17. Thử lại thành công. |
| TC-08 | Đạt. Làm chậm phản hồi Shanghai rồi chuyển Hangzhou và Jilin. Inspector, bộ lọc và dữ liệu cuối cùng đúng Jilin. |
| TC-09 | Một phần. Kiểm tra nút quản trị, hai phiên đăng nhập và phạm vi chung phía máy chủ. Chưa kiểm chứng cách ly theo người dùng do thiếu xác thực backend. |
| TC-10 | Đạt trong các luồng hiện có được chạy. Lớp dữ liệu, khoanh vùng, liên kết nhóm với tác vụ, giới hạn bốn đối tượng, A* ở Jilin, năm màn báo cáo, ba bước Prefect, mục mô phỏng chỉ đọc và khôi phục khi API lỗi. Không kiểm chứng AI, giao thông, cảnh báo hoặc kết quả SC-05 vì chưa có dịch vụ. |

Đã thử các chiều rộng 390, 960, 1280 và 1440 px. [Ảnh trên điện thoại](mobile.png). Có thử tùy chọn tối và tiếng Anh. Một số nhãn động vẫn hiển thị tiếng Việt. Bản đồ dùng nền sáng.

Không có bước build. Sáu kiểm thử Python chạy bằng `python3 -B -m unittest discover -s tests`. Kiểm tra cú pháp JavaScript và Python, git diff --check và git diff --cached --check đạt. Không thêm gói runtime, không thay đổi dữ liệu gốc.

## Tệp V4

- frontend/spatial.py và frontend/serve.py triển khai thông tin địa lý, tổng hợp và truy vấn giới hạn.
- frontend/public/spatial.js, spatial.css và preferences.js triển khai giao diện, trạng thái và nhãn.
- frontend/tests/spatial.cjs và test_spatial.py kiểm tra trình duyệt và hợp đồng dữ liệu.
- frontend/README.md, docs/spatial/README.md, tài liệu này và tám ảnh PNG trong docs/spatial/v4.

Bước tiếp theo là xác thực theo tài khoản phía máy chủ, tổng hợp theo vùng hiển thị cho các khoảng ngày lớn và nối với nguồn cảnh báo, phiên mô phỏng khi có định danh dữ liệu đã kiểm chứng.
