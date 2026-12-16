# VASHA Express · Frontend

Giao diện dùng HTML, CSS và JavaScript thuần trong [public/](public/). [serve.py](serve.py) phục vụ tệp tĩnh và chuyển tiếp truy vấn phân tích sang FastAPI của nhóm Data Engineering (DE). Không có bước build hay cài gói npm, pip cho frontend.

## Chạy trên máy cá nhân

Các lệnh dưới đây chạy từ thư mục gốc của repo. Team nên dùng **Python 3.12.x** để cùng môi trường với máy phát triển (3.12.10). Mã hiện tại cần Python 3.9 trở lên vì dùng `str.removeprefix`. Trên Windows có thể thay `python3` bằng `py -3.12`.

```sh
python3 --version
python3 frontend/serve.py
```

Mở [trang chủ](http://127.0.0.1:3000/) hoặc [đăng nhập](http://127.0.0.1:3000/login). Dùng thống nhất địa chỉ `127.0.0.1:3000`. Nếu đổi sang `localhost`, trình duyệt sẽ dùng vùng lưu tài khoản khác. Mở trực tiếp tệp HTML hoặc dùng Live Server sẽ thiếu định tuyến và proxy API. Nhấn Ctrl+C để dừng.

### Khi cần dữ liệu phân tích

Dùng terminal thứ hai với Docker Compose hỗ trợ `--wait`. Nếu bản checkout đã có `dataengineer/docker-compose.yml`, chạy các lệnh Docker từ gốc repo đó. Nếu chỉ có nhánh `frontend/tan-tai`, lấy bản DE tương thích vào thư mục riêng để giữ nguyên frontend đang chạy.

```sh
git clone --branch de-feat/init --single-branch https://github.com/CaoTienTrinh/Pipeverse.git ../Pipeverse-DE
cd ../Pipeverse-DE
git switch --detach 990c36a441fe957eb1bc310974e3329781a9dbcb
```

Lần đầu, chuẩn bị cấu hình và dữ liệu Gold theo [README của DE](https://github.com/CaoTienTrinh/Pipeverse/blob/990c36a441fe957eb1bc310974e3329781a9dbcb/dataengineer/README.md). Giữ lại tệp `.env` đã có trên máy. Chạy các lệnh sau ở thư mục gốc chứa `dataengineer/`.

```sh
docker compose version
docker compose -f dataengineer/docker-compose.yml up -d --wait
curl -fsS http://127.0.0.1:8080/health
```

Trên macOS, nếu Docker Desktop đang dùng context `desktop-linux`, có thể dùng `docker --context desktop-linux compose` thay cho `docker compose`. API cần lắng nghe ở cổng 8080 theo cấu hình của `serve.py`. Nếu proxy trả 502, kiểm tra cổng và trạng thái FastAPI. Nếu API hoạt động nhưng bảng trống, kiểm tra dữ liệu Gold và bộ lọc.

## Phân chia công việc

| Phạm vi | Tệp trong `frontend/` |
| --- | --- |
| Trang chủ và hình ảnh | `public/vasha-home/` |
| Đăng nhập, quên và đổi mật khẩu | `public/login.html`, `public/login.css`, `public/login.js`, `public/assets/` |
| Tài khoản demo và phiên đăng nhập | `public/demo-accounts.js` |
| Giao diện theo vai trò, hồ sơ | `public/vasha-user.html`, `public/vasha-admin.html` |
| Phân tích dùng chung | `public/analysis.js`, `public/analysis.css` |
| Giao diện, ngôn ngữ và chính sách | `public/workspace-theme.css`, `public/preferences.*`, `public/dieu-khoan.html`, `public/quyen-rieng-tu.html`, `public/luu-tru.html`, `public/policy.*`, `public/assets/policy.svg` |
| Định tuyến và proxy | `serve.py` |

Hai trang User và Admin có CSS và JavaScript viết trực tiếp trong HTML. Khi cùng sửa một trang, hãy thống nhất trước ai phụ trách phần header, hồ sơ hoặc quản trị. Ưu tiên sửa tệp dùng chung nếu chức năng đã nằm ở đó.

Trên trang chủ, **Cài đặt giao diện → Chuyển động** có hai lựa chọn. **Theo thiết bị** tôn trọng chế độ giảm chuyển động của hệ điều hành. **Tạm dừng** dừng hoạt cảnh tự chạy và chuyển động khi rê chuột. Trình duyệt lưu lựa chọn trong `localStorage` với khóa `vasha-home-motion` (`auto` hoặc `paused`). Các trang khác không dùng tùy chọn này.

### Bảng màu trang chủ đã chốt

Dùng các biến trong `public/vasha-home/homepage.css` cho cả hai giao diện. Giữ nền xanh đậm `--deep` (#063E3C) cho nhãn **Tính năng** và **Cách hoạt động**, với chữ vàng `--signal` (#FFC940). Dùng cùng màu vàng cho nút chính. Các màu bổ trợ gồm cyan `--cyan` (#2EC7BD), san hô `--coral` (#FF9877) và kem `--cream` (#FFF7E6). Với chữ và nền thay đổi theo giao diện, dùng các biến theo vai trò như `--ink`, `--muted` và `--wash`.

### Tài khoản và hồ sơ

- Tên đăng nhập quản trị ban đầu là `admin`. Nhận mật khẩu khởi tạo qua kênh nội bộ. Admin và User mới phải đổi mật khẩu lần đầu.
- Admin cấp tài khoản User. Khi User quên mật khẩu, Admin mở **Quản trị → Chi tiết → Cấp lại mật khẩu**. Việc cấp lại làm mất hiệu lực phiên cũ.
- Cả hai vai trò mở **Hồ sơ cá nhân** bằng avatar hoặc tên ở đầu trang và có thể chọn **Đổi mật khẩu**. Thanh chức năng không có mục hồ sơ riêng.
- Tài khoản demo nằm trong `localStorage`, phiên đăng nhập nằm trong `sessionStorage` theo tab. Thành viên khác cần tạo dữ liệu thử trên trình duyệt của mình. Bản nội bộ chưa có xác thực tập trung hoặc gửi email khôi phục. Chỉ dùng dữ liệu thử.

### Hợp đồng với DE

Từ trang User hoặc Admin, chọn **Phân tích**. Các đường dẫn tắt `/dashboard`, `/dashboard/trends`, `/dashboard/regions` và `/dashboard/operations` chuyển đến trang User, lần lượt mở Tổng quan, Xu hướng, So sánh khu vực và Chi tiết vận hành.

Trình duyệt gửi `GET /api/logistics/<endpoint>` tới cổng 3000. Proxy chuyển tiếp tham số truy vấn đến `http://127.0.0.1:8080/api/v1/logistics/<endpoint>`. Danh sách cho phép gồm `time-trend`, `compare-modes`, `regions`, `couriers`, `delivery-duration`, `pickup-duration`, `pickup-sla` và `spatial-density`. Khởi động lại serve.py sau khi cập nhật proxy. Không cần cài thêm gói hay chạy lại pipeline nếu đã có Gold.

### Phân tích và bản đồ

- [Chất lượng dịch vụ](http://127.0.0.1:3000/dashboard/quality) dùng SLA lấy hàng. Khoảng ngày áp dụng cho màn này, xu hướng ngày và khối lượng theo giờ/thứ. KPI tổng quan và các so sánh toàn kỳ giữ nguyên khi đổi ngày. Ngày tính theo lúc nhận, năm tham chiếu 2021. Tăng trưởng chỉ so sánh các kỳ liền kề đủ ngày, không bù số 0 cho ngày thiếu.
- [Bản đồ 3D](http://127.0.0.1:3000/density) dùng MapLibre GL JS 5.6.2 đóng gói trong `public/vendor/maplibre/`. Khởi động lại `serve.py` sau khi cập nhật. Cần WebGL 2, Internet cho OpenFreeMap và Overture Maps, FastAPI cổng 8080 và Silver. Phân tích → Luồng dữ liệu cần Prefect cổng 4200. Đọc [hướng dẫn MAP-01 V4 và kết quả nghiệm thu](../docs/spatial/v4/README.md).
- Bản đồ mở ở Tất cả thành phố. Trong `/api/logistics/`, các endpoint đọc gồm `map-geography`, `map-overview`, `map-tasks` và `map-pipeline`. Biến môi trường `VASHA_MAP_CITIES` giới hạn các API địa lý và tác vụ cho cả tiến trình, ví dụ `VASHA_MAP_CITIES=Jilin,Yantai python3 frontend/serve.py` từ gốc repo. Chỉ chạy cục bộ với dữ liệu thử. Máy chủ chưa xác thực theo vai trò.
- Mẫu thử tối đa 100.000 dòng/file thiếu một số vùng. Không dùng để so sánh nhu cầu thật. Nhóm nhân viên tách theo thành phố và nghiệp vụ. Scatter dùng các dòng nhân viên đã chọn. Thời lượng hợp lệ theo DE lớn hơn 0 và tối đa 24 giờ. Các bảng có nút CSV, biểu đồ Canvas hỗ trợ PNG. Kiểm tra lại cả hai vai trò khi thay đổi `public/insights.js`, `public/spatial.js`, `public/spatial.css`, `public/insights.css` hoặc `public/analysis.js`.

## Phối hợp qua Git

1. Thống nhất nhánh tích hợp với team. Kiểm tra `git status --short` và `git fetch origin`. Khi thư mục làm việc sạch, tạo nhánh riêng bằng `git switch -c feat/ten-tinh-nang origin/ten-nhanh-tich-hop`. Thay hai tên mẫu bằng tên thực tế.
2. Mỗi pull request (PR) tập trung vào một tính năng. Báo trước khi sửa cùng tệp, đổi công nghệ, phiên bản Python, cổng, cấu trúc API hoặc định dạng dữ liệu trình duyệt. Ghi cách chuyển đổi và cập nhật tài liệu trong cùng PR.
3. Trước khi commit, xem cả thay đổi trên đĩa và nội dung đã đưa vào vùng chờ. Chỉ dùng `git add` với các đường dẫn thuộc phần việc của mình.

   ```sh
   git status --short --untracked-files=all -- frontend
   git diff -- frontend
   git diff --cached --name-status
   git diff --cached --check
   ```

   Nếu thấy `AD` ở bộ tệp cũ hoặc `??` ở `frontend/public/` và `frontend/serve.py`, hãy đối chiếu với người đang làm trước khi commit. Git chỉ ghi nội dung đã đưa vào vùng chờ. Một commit chỉ chứa README sẽ chưa đủ để đồng đội chạy ứng dụng nếu mã nguồn mới vẫn chưa được theo dõi.

4. Cập nhật từ nhánh tích hợp theo quy trình của team, xử lý xung đột theo từng phần rồi chạy lại các bước kiểm tra bên dưới. Trong PR, ghi phiên bản Python, màn hình đã thử, kết quả và phần chưa kiểm tra.

## Kiểm tra trước khi gửi PR

- Mở trang chủ và đăng nhập. Kiểm tra Console và Network để phát hiện lỗi JavaScript, tệp thiếu hoặc sai chữ hoa/thường.
- Nếu sửa tài khoản hoặc header, thử cả User và Admin. Bấm avatar, chuyển tab hồ sơ, kiểm tra quyền chỉnh sửa, đổi mật khẩu và đăng xuất bằng tài khoản thử.
- Nếu sửa giao diện, thử màn hình 390 px, 960 px và 1280 px, sáng/tối và tiếng Việt/Anh. Chuyển qua lại giữa đăng nhập và quên mật khẩu, kiểm tra xe luôn nằm trong màn hình.
- Nếu sửa phân tích, thử cả bốn màn, bộ lọc ngày, dữ liệu trống và tình huống API không khả dụng.

Xem thêm [quy ước cho trợ lý lập trình](AGENTS.md).

## Mascot VASHA

Bảy trang HTML dùng chung `public/mascot.js` và `public/mascot.css`. Mascot dùng hình giao hàng có sẵn. Sau 25 giây không tương tác, lời nhắc xuất hiện tối đa một lần cho mỗi màn hình trong phiên tab. Trạng thái tắt nhắc và các mục đã mở nằm trong `sessionStorage` với khóa `vasha-mascot-v1`.

Gọi `window.VashaMascot.connect(provider)` sau khi `mascot.js` đã chạy để bật ô nhập. Hàm nhận một đối tượng gồm `message` (câu hỏi), `view` (màn hình), `language` (vi hoặc en) và `signal` (AbortSignal). Trả về chuỗi hoặc Promise chứa chuỗi. Chuyển signal cho fetch để hủy yêu cầu khi người dùng đóng hộp thoại hoặc chuyển màn hình. Giữ khóa API ở máy chủ. Gọi `window.VashaMascot.connect(null)` để ngắt kết nối.

Có thể thử giao diện trong Console mà không gọi dịch vụ ngoài.

```js
window.VashaMascot.connect(async ({ language, message }) =>
  language === 'vi' ? `Mình đã nhận câu hỏi “${message}”` : `I received your question “${message}”`
);
```

## Mật độ giao thông trên Bản đồ 3D

Sau khi chọn thành phố, mở **Lớp dữ liệu → Mật độ giao thông → Chọn tệp giao thông**. Trình duyệt đọc một ảnh chụp dữ liệu theo thời điểm, tối đa 5 MB. Tệp không được gửi lên máy chủ. Đổi thành phố hoặc rời bản đồ sẽ gỡ dữ liệu. Bộ lọc ngày và giờ của LaDe chỉ áp dụng cho tác vụ.

Dùng GeoJSON `FeatureCollection` với các trường cấp gốc sau.

- `city` trùng tên thành phố đã chọn, ví dụ `Shanghai`.
- `source` ghi nguồn số liệu, tối đa 100 ký tự.
- `observed_at` là thời điểm đo theo ISO 8601 có múi giờ.
- `features` chứa các đoạn đường `LineString` theo WGS84, mỗi điểm có kinh độ rồi vĩ độ. Mỗi đoạn có `properties.vehicles_per_km` là số xe trên mỗi km tại thời điểm đo, giá trị số không âm.

Thang màu đi từ xanh qua vàng, cam đến đỏ theo các mốc 0, 20, 50 và 100 xe/km. Đây là thang hiển thị mật độ. Để đánh giá ùn tắc còn cần vận tốc, số làn và khả năng thông hành. Bấm vào đoạn có màu để xem giá trị cụ thể. Không dùng số tác vụ LaDe để suy ra số xe.

### Công trình bổ sung

Từ mức thu phóng 14, `public/building-tiles.js` đọc các vùng byte cần thiết của [Overture Maps Buildings](https://docs.overturemaps.org/examples/overture-tiles/) bản 2026-11-18.0 trên S3. Chỉ các ô bản đồ đang xem được yêu cầu. Trình duyệt giữ tối đa chín thư mục chỉ mục và dùng bộ nhớ đệm ô của MapLibre. Trình duyệt không hỗ trợ giải nén gzip qua DecompressionStream tiếp tục dùng lớp OpenFreeMap.

Lớp bổ sung loại các hình có nguồn hình học OpenStreetMap và công trình ngầm. Dữ liệu địa phương gồm [hình bao công trình Đông Á](https://doi.org/10.5281/zenodo.8174931). Xem [nguồn và giấy phép của Overture](https://docs.overturemaps.org/attribution/). Đây là dữ liệu tham khảo theo đợt phát hành, có thể khác thời điểm của tác vụ LaDe. Kiểm tra lại đường dẫn, tên trường, nén và mức thu phóng khi đổi bản lưu trữ.
