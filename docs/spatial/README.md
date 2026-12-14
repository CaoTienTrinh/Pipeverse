# VASHA Express · Bàn giao bản đồ 3D

## MAP-01 V4

[Xem hướng dẫn, ảnh và kết quả kiểm thử bản đa cấp](v4/README.md). Các nội dung bên dưới lưu lại phiên bản trước V4.

Ngày kiểm tra 14/12/2026. Phạm vi là máy phát triển cục bộ, hai phiên trình duyệt tách biệt, dữ liệu LaDe mẫu. Không sử dụng cho điều phối xe. Máy chủ hiện chưa xác thực người gọi, kể cả khi giao diện yêu cầu đăng nhập.

## Phase 0 · Khảo sát trước thay đổi

| Mã | Hiện trạng ban đầu | Trạng thái sau kiểm thử | Bằng chứng và phần còn thiếu |
|---|---|---|---|
| MAP-01 | Partial · Canvas chiếu lưới | Partial | [Jilin](map-user.png), [Thượng Hải](buildings.png), [điện thoại](mobile.png). Đã tải đường, nước, nhãn, công trình và dữ liệu. Độ phủ OSM khác nhau. Chưa thử đầy đủ mọi thao tác camera. |
| MAP-02 | Partial · tô màu ô | Partial | Có cấu hình lớp, độ đục, chú giải, lớp tác vụ và lịch sử. Thiếu môi trường, rủi ro, ngày cập nhật từng ô OSM. |
| MAP-03 | Partial · bảng tổng hợp Gold | Partial | Tìm nhóm, giới hạn bốn, mở các tác vụ theo giờ nhận. Điểm cuối là tác vụ cuối trong bộ lọc. Chưa có GPS, cảnh báo hoặc tối ưu P1. |
| MAP-04 | Not Implemented | Partial | Tác vụ, sự kiện ghi nhận, liên kết ngược, so sánh, truy xuất đến Silver. Chưa có khóa xác thực ghép đơn, ETA hay rủi ro. |
| MAP-05 | Partial · điểm nóng lưới | Partial | Cột lục giác, 10 ô nhiều tác vụ nhất và hai vùng chữ nhật. Cảnh báo nghiệp vụ, AI, VLRI bị chặn do thiếu đầu vào. |
| MAP-06 | Partial · Prefect chạy độc lập | Partial | [Các bước thật](pipeline.png), khối CSS phối cảnh, trạng thái, thời lượng, đầu vào và đầu ra logic, lịch sử tải theo yêu cầu. Chưa có log chi tiết, đồ thị động, điều khiển hay truyền sự kiện. |
| MAP-07 | Blocked | Blocked | Danh mục SC-01 đến SC-06 chỉ nêu phạm vi. Không có hợp đồng phát theo phiên, quyền điều khiển hoặc kết quả. |
| MAP-08 | Partial · tài khoản demo | Partial | [Admin](map-admin.png) và [User](map-user.png) dùng chung giao diện. Chưa có phân quyền máy chủ hoặc đồng bộ sự kiện giữa phiên. |
| MAP-09 | Not Implemented | Partial | [Tuyến tham khảo P0](route.png) và phương án khác trên mạng cục bộ, chênh lệch mét. Chưa hỗ trợ luật giao thông, thời gian, rủi ro, P1, P2. |

**Implemented & Verified** áp dụng cho các luồng con có bằng chứng bên dưới. **Implemented but Not Verified** gồm toàn màn hình, đo khoảng cách và mọi tổ hợp độ đục. **Not Implemented** gồm xuất thí nghiệm, tối ưu phân công và mô hình AI. **Blocked** chỉ các đầu việc cần hợp đồng hoặc dịch vụ chưa có. Không có phân hệ nào được nghiệm thu đầy đủ.

### Kiến trúc quan sát được

- Repo Pipeverse-Frontend có HTML, CSS, JavaScript thuần, Python HTTP server, trang chủ, đăng nhập, workspace User và Admin, hồ sơ, quản trị, chính sách và báo cáo. Logo PNG và font VashaInter hiện hữu được giữ nguyên. Các tệp API, AI và main trong backend/app là khung rỗng. airflow/dags chưa có DAG thực thi.
- Thư mục bên cạnh Pipeverse-DE/dataengineer có FastAPI, Prefect, MinIO và DuckDB. Kiểm tra health, warehouse/tables, Silver và lịch sử Prefect. Luồng build-logistics-medallion có thể bỏ qua đồng bộ Bronze rồi xây Silver và Gold. Không thể quy kết bản ghi đang xem thuộc một lần chạy cụ thể chỉ từ thời điểm tải.
- Các endpoint logistics cũ giữ nguyên, gồm time-trend, compare-modes, regions, couriers, delivery-duration, pickup-duration, pickup-sla và spatial-density. Điều hướng /density tiếp tục vào workspace. Canvas trong density.js không còn được nạp. Không thay đổi trang đăng nhập, trang chủ, video hoặc schema.
- Các webhook crawl OpenStreetMap, Open-Meteo và replay trong DE không chứng minh có chuỗi sự kiện lịch sử đồng bộ, quyền thao tác hoặc phiên SC-05. Không gọi webhook ghi dữ liệu. Không cài thêm dịch vụ nền.

## Cách chạy

1. Dùng hướng dẫn Docker và chuẩn bị Gold/Silver trong [README frontend](../../frontend/README.md). Kiểm tra FastAPI ở 127.0.0.1 cổng 8080, Prefect ở cổng 4200. Cần WebGL 2 và kết nối OpenFreeMap.
2. Từ gốc repo, khởi động lại bằng `python3 frontend/serve.py`. Nếu tiến trình cũ còn chạy, dừng tiến trình đó trước khi chạy lại trên cùng cổng. Dùng [đăng nhập](http://127.0.0.1:3000/login), chọn Bản đồ 3D. Tài khoản lưu theo origin. Chuyển cổng sẽ thay đổi kho tài khoản của trình duyệt.
3. Chọn ngày theo thời điểm nhận. Mặc định dùng ngày nhiều tác vụ có tọa độ hợp lệ nhất, ưu tiên ngày gần nhất nếu bằng nhau. Thanh giờ lấy lũy kế trước mốc giờ. KPI chỉ tính tập đang lọc, không phụ thuộc khung nhìn. Nút Vừa khung ở Cài đặt bản đồ.
4. Chọn Tài xế hoặc Đơn hàng. Bấm lại để bỏ chọn. Chọn hai tác vụ gần nhau và đợi tải đường ở zoom từ 13 để tính tuyến. Trong Phân tích không gian, chọn hai góc để tạo vùng. Hai vùng gần nhất được giữ. Phân tích → Luồng dữ liệu cho phép đổi lần chạy, chọn bước và tải lại.
5. Không có bước build. Trong frontend chạy `python3 -B -m unittest discover -s tests`. Kiểm thử trình duyệt cần Playwright và Chrome chỉ trong môi trường kiểm thử. Chạy `node tests/spatial.cjs user` rồi `node tests/spatial.cjs admin`. Có thể đặt VASHA_URL và CAPTURE trỏ tới origin và thư mục ảnh đã tồn tại. Dùng ngữ cảnh trình duyệt mới với tài khoản thử tạo tại chỗ. Kiểm thử chèn tham chiếu map vào riêng trang thử để đếm công trình. Không sửa tài khoản trình duyệt thật.

## Dữ liệu và giới hạn

- GET /api/logistics/map-tasks?city=Jilin lấy lịch ngày. Thêm &day=2021-06-08 để lấy tối đa 5.000 tác vụ sắp theo accept_dt. Proxy chỉ dựng SELECT cố định đến POST /warehouse/sql, giới hạn năm thành phố và ngày hợp lệ. Không chuyển tiếp SQL từ trình duyệt. Bộ lọc nghiệp vụ và giờ áp dụng sau giới hạn. Dữ liệu lịch sử có lấy mẫu, không dùng suy rộng nhu cầu thành phố.
- Silver cung cấp order_id, courier_key, region_id, task_type, lat, lng, accept_dt, finish_dt, is_valid_duration. Khóa nhóm gồm nghiệp vụ, thành phố và mã tài xế. Thời gian nguồn không kèm múi giờ, năm tham chiếu 2021, không tự chuyển sang giờ Việt Nam. DE quy ước WGS84, chưa đối soát sai lệch từng tọa độ với đường thực.
- GET /api/logistics/map-pipeline đọc Prefect qua flow_runs/filter và task_runs/filter, lọc tên luồng, tối đa năm lần và 100 task mỗi lần. Chỉ trả tên, trạng thái, thời gian bắt đầu và thời lượng. Không trả tham số, log thô hoặc token.
- Bản đồ nền dùng [OpenFreeMap](https://openfreemap.org/), OpenMapTiles và [OpenStreetMap](https://www.openstreetmap.org/copyright). Trình duyệt gửi yêu cầu ô bản đồ và glyph đến nhà cung cấp, không gửi danh sách tác vụ. Chiều cao dùng render_height hoặc 8 m khi thiếu, không coi là đo đạc. Dữ liệu nền có thể mới hơn thời điểm LaDe.
- Lưới lục giác cục bộ có bán kính 95 m, khe hở hiển thị 8 m. Tính khoảng cách và diện tích xấp xỉ theo mặt phẳng địa phương. Nhóm điểm nóng xếp theo số tác vụ, không thể hiện kẹt xe. Thứ tự theo giờ nhận, không đại diện đường đã đi.
- A* chạy trên các đỉnh trùng tọa độ của đường đã tải, đồ thị vô hướng, ghép đỉnh gần nhất tối đa 250 m. Phương án khác tăng chi phí trên cạnh đã dùng. Khoảng cách không gồm phần nối từ tác vụ đến đỉnh. Phạm vi tải, độ chi tiết và tính liên thông có thể làm thay đổi kết quả. Không vẽ đường thẳng khi thất bại. Cần bộ định tuyến có hướng và dữ liệu giao thông được xác thực trước khi sử dụng thực địa.


## Kết quả kiểm thử tích hợp

Chrome qua Playwright trên máy phát triển ở cổng 3010 để giữ nguyên tiến trình cũ cổng 3000. Hai lần chạy cuối trả mã 0. Các ảnh nằm cạnh báo cáo. Tài khoản thử chỉ dùng trong bộ nhớ trình duyệt biệt lập.

| Bước nghiệm thu | Kết quả | Bằng chứng hoặc điều kiện thiếu |
|---|---|---|
| 1–2 | Đạt ở mức demo | Đăng nhập Admin bằng form, mở Jilin ngày 08/06/2021. [Ảnh](map-admin.png). |
| 3 | Một phần | Lớp tác vụ có dữ liệu, tài xế lấy theo courier_key. Thiếu giao thông, thời tiết. Chưa thử đồng thời cả bốn lớp. |
| 4–6 | Đạt với tác vụ | tests/spatial.cjs chọn nhóm, mở danh sách, chọn tác vụ, kiểm tra thời gian kết thúc. Chọn đối tượng thứ năm vẫn giữ 4/4. |
| 7 | Một phần | [Tuyến](route.png) từ hai dòng thứ 2 và 9 của ngày trên. Đề xuất 5.907 m. Đã gặp tình huống không tìm được đường ở cặp khác. Không phải hành trình thực. |
| 8 | Đạt | Kiểm tra mục Mô phỏng sau khi mở Phân tích. Danh mục không có nút thực thi. |
| 9–10 | Blocked | Thiếu phiên SC-05 và bộ phát dữ liệu mưa, ùn tắc. |
| 11 | Blocked | Không có lần chạy gắn với SC-05. [Lịch sử độc lập](pipeline.png) có ba bước COMPLETED. |
| 12–15 | Blocked | Không có luồng AI, phát cảnh báo và cập nhật tuyến theo phiên. |
| 16 | Một phần | So sánh khoảng cách tuyến tĩnh trên OSM. Không có tuyến sau sự kiện SC-05. |
| 17 | Một phần | Có đường dẫn logic từ tác vụ tới bảng Silver và trạng thái Prefect. Thiếu khóa nối kết quả với run. |
| 18 | Một phần | [User](map-user.png) nhận cùng 1.104 tác vụ, 58 nhóm, 575 ô như Admin ở phiên khác. Chưa có đồng bộ trực tiếp SC-05. |
| 19 | Một phần | User không có nút quản trị và điều khiển mô phỏng. Không suy ra quyền backend từ kiểm tra này. |
| 20 | Blocked | Chưa có phiên hoặc kết quả thực nghiệm để xuất. |

- Đo từ lúc bắt đầu bấm Bản đồ 3D đến KPI khác 0 trong hai lượt cuối, User 672 ms, Admin 595 ms. Đây là phép đo cục bộ, không phải thời gian tải hết ô nền hay FPS. Thượng Hải có 308 đối tượng công trình trong các ô đã tải tại điểm thử, có thể gồm mảnh trùng lặp.
- Thử chiều rộng 390, 960, 1280, 1440 px ở chiều cao 900 px, không tràn ngang trang. Thử tiếng Việt, tiếng Anh và tùy chọn tối. Bản đồ giữ nền sáng. Một số thông báo và chi tiết chuyên sâu vẫn bằng tiếng Việt.
- Cả hai vai trò mở được năm màn báo cáo cũ, đổi thành phố, bật lớp, chọn vùng, xem lịch sử Prefect, xử lý danh sách ngày trống và tải lại sau HTTP 503 chủ động tạo trong Playwright. Không có lỗi JavaScript chưa xử lý. Ba kiểm thử Python đạt. node --check và hai kiểm tra git diff --check đạt. Không có bước build frontend.

## Tệp thay đổi và bước tiếp

- Sửa frontend/public/vasha-user.html, vasha-admin.html, analysis.js, preferences.js, frontend/serve.py, frontend/README.md. Giữ các thay đổi có sẵn của nhóm.
- Thêm frontend/spatial.py, frontend/public/spatial.js, spatial.css, vendor/maplibre/{maplibre-gl.js,maplibre-gl.css,LICENSE.txt}, frontend/tests/{spatial.cjs,test_spatial.py}, docs/spatial/README.md và sáu ảnh PNG được liên kết ở trên. MapLibre GL JS 5.6.2 là thư viện runtime mới, đóng gói nội bộ, chỉ nạp JS khi mở bản đồ. Không cần npm trong môi trường chạy.
- Ưu tiên xác thực tập trung và giới hạn phạm vi từng truy vấn trước khi chia sẻ qua mạng. Tiếp theo là API đồ thị đường có luật lưu thông, dữ liệu môi trường cùng thời gian, định danh phiên và log đã loại bỏ dữ liệu nhạy cảm. Chỉ khi có các điều kiện đó mới thử lại SC-05, ETA, VLRI, các thao tác ghi và phân quyền liên phiên.
