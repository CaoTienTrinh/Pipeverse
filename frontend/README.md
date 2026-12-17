# VASHA Express · Frontend

Ứng dụng dùng React 19, TypeScript, Vite 7 và React Router. Dự án dùng bản WebAssembly của Rollup để tương thích với các máy Windows hạn chế nạp thư viện native.

## Chạy trên máy cá nhân

Dùng Node.js 24 và npm. Từ thư mục `frontend/` chạy

```sh
npm ci
npm run dev
```

Mở [trang chủ](http://127.0.0.1:3000/) hoặc [đăng nhập](http://127.0.0.1:3000/login). Vite sẽ cập nhật giao diện khi sửa mã nguồn.

- `npm run build` kiểm tra kiểu TypeScript và tạo `dist/`.
- `npm run preview` chạy thử bản build. Nếu cần chạy bản tĩnh trên cùng cổng, dừng Vite trước rồi dùng `python -B serve.py` sau khi build. Khi dùng Python, cần build lại sau mỗi lần sửa.
- Tài khoản demo và cài đặt tách theo địa chỉ và cổng. Dùng 127.0.0.1 cổng 3000 nếu muốn dùng lại tài khoản đã lưu tại đó.
- `npm test` sau khi build dùng Chrome đã cài và Playwright với hồ sơ tạm, tự mở máy chủ thử ở cổng 4173. Khi Vite đang chạy, dùng `node tests/spatial.cjs admin` và `node tests/spatial.cjs user` để kiểm tra thêm bản đồ.
- Khi triển khai máy chủ khác, chuyển các đường dẫn trang về `index.html` và dành riêng `/api` cho Backend. Đảm bảo truy cập trực tiếp các URL cũ như `/dashboard/trends` và `/vasha-admin.html?view=analysis&section=quality` hoạt động.

## Phân chia công việc

| Phạm vi | Tệp trong `frontend/` |
| --- | --- |
| Điểm vào, đường dẫn cũ và kiểm tra phiên | `index.html`, `src/main.tsx` |
| Trang chủ và đăng nhập | `src/pages/Home.tsx`, `src/pages/Login.tsx` |
| Admin và User dùng chung | `src/pages/Workspace.tsx`, `Profile.tsx`, `Accounts.tsx` trong cùng thư mục |
| Phiên và tài khoản demo | `src/contexts/Session.tsx`, `src/services/accounts.ts` |
| Phân tích và bản đồ | `src/pages/Dashboard.tsx`, `src/graphics/analysis.js`, `insights.js`, `spatial.js` |
| Thành phần chung và ngôn ngữ | `src/components/`, `src/hooks/`, `src/utils/` |
| CSS, hoạt cảnh, ảnh và thư viện bản đồ | `src/styles/`, `src/graphics/`, `public/` |
| Chính sách | `src/pages/Terms.tsx`, `Privacy.tsx`, `Storage.tsx` trong cùng thư mục |

Các component React quản lý điều hướng, biểu mẫu, trạng thái và quyền hiển thị. Các mô-đun JavaScript xử lý Canvas, video, MapLibre, dịch giao diện, tùy chọn và mascot. Giữ các thao tác DOM của mô-đun đồ họa trong vùng riêng do React cấp.

## Kết nối dữ liệu

`src/services/api.ts` tạo Axios client với `VITE_API_BASE_URL` mặc định là `/api`. Đặt URL công khai trong `.env.local` khi nhóm chốt Backend. Mọi biến VITE đều có thể đọc từ trình duyệt. Giữ thông tin truy cập PostgreSQL phía máy chủ. Hiện chưa có hợp đồng REST. Dashboard nhận hàm `report` tùy chọn để chuyển dữ liệu tổng hợp vào bộ vẽ khi đã tích hợp.

Trên trang chủ, **Cài đặt giao diện → Chuyển động** có hai lựa chọn. **Theo thiết bị** tôn trọng chế độ giảm chuyển động của hệ điều hành. **Tạm dừng** dừng hoạt cảnh tự chạy và chuyển động khi rê chuột. Trình duyệt lưu lựa chọn trong `localStorage` với khóa `vasha-home-motion` (`auto` hoặc `paused`). Các trang khác không dùng tùy chọn này.

### Bảng màu trang chủ đã chốt

Dùng các biến trong `src/styles/homepage.css` cho cả hai giao diện. Giữ nền xanh đậm `--deep` (#063E3C) cho nhãn **Tính năng** và **Cách hoạt động**, với chữ vàng `--signal` (#FFC940). Dùng cùng màu vàng cho nút chính. Các màu bổ trợ gồm cyan `--cyan` (#2EC7BD), san hô `--coral` (#FF9877) và kem `--cream` (#FFF7E6). Với chữ và nền thay đổi theo giao diện, dùng các biến theo vai trò như `--ink`, `--muted` và `--wash`.

### Tài khoản và hồ sơ

- Tên đăng nhập quản trị ban đầu là `admin`. Nhận mật khẩu khởi tạo qua kênh nội bộ. Admin và User mới phải đổi mật khẩu lần đầu.
- Admin cấp tài khoản User. Khi User quên mật khẩu, Admin mở **Quản trị → Chi tiết → Cấp lại mật khẩu**. Việc cấp lại làm mất hiệu lực phiên cũ.
- Cả hai vai trò mở **Hồ sơ cá nhân** bằng avatar hoặc tên ở đầu trang và có thể chọn **Đổi mật khẩu**. Thanh chức năng không có mục hồ sơ riêng.
- Tài khoản demo nằm trong `localStorage`, phiên đăng nhập nằm trong `sessionStorage` theo tab. Thành viên khác cần tạo dữ liệu thử trên trình duyệt của mình. Bản nội bộ chưa có xác thực tập trung hoặc gửi email khôi phục. Chỉ dùng dữ liệu thử.

### Phân tích và bản đồ

Máy chủ chỉ phục vụ giao diện. Năm tab Phân tích hiển thị trạng thái trống khi chưa kết nối nguồn dữ liệu. Không tạo số liệu giả. Bản đồ nền dùng MapLibre và cần kết nối mạng để tải các lớp bản đồ.

## Phối hợp qua Git

1. Thống nhất nhánh tích hợp với team. Kiểm tra `git status --short` và `git fetch origin`. Khi thư mục làm việc sạch, tạo nhánh riêng bằng `git switch -c feat/ten-tinh-nang origin/ten-nhanh-tich-hop`. Thay hai tên mẫu bằng tên thực tế.
2. Mỗi pull request (PR) tập trung vào một tính năng. Báo trước khi sửa cùng tệp, đổi công nghệ, phiên bản Node.js, cổng, cấu trúc API hoặc định dạng dữ liệu trình duyệt. Ghi cách chuyển đổi và cập nhật tài liệu trong cùng PR.
3. Trước khi commit, xem cả thay đổi trên đĩa và nội dung đã đưa vào vùng chờ. Chỉ dùng `git add` với các đường dẫn thuộc phần việc của mình.

   ```sh
   git status --short --untracked-files=all -- frontend
   git diff -- frontend
   git diff --cached --name-status
   git diff --cached --check
   ```

   Nếu thấy `AD` ở bộ tệp cũ hoặc `??` ở `frontend/public/` và `frontend/serve.py`, hãy đối chiếu với người đang làm trước khi commit. Git chỉ ghi nội dung đã đưa vào vùng chờ. Một commit chỉ chứa README sẽ chưa đủ để đồng đội chạy ứng dụng nếu mã nguồn mới vẫn chưa được theo dõi.

4. Cập nhật từ nhánh tích hợp theo quy trình của team, xử lý xung đột theo từng phần rồi chạy lại các bước kiểm tra bên dưới. Trong PR, ghi phiên bản Node.js, màn hình đã thử, kết quả và phần chưa kiểm tra.

## Kiểm tra trước khi gửi PR

- Mở trang chủ và đăng nhập. Kiểm tra Console và Network để phát hiện lỗi JavaScript, tệp thiếu hoặc sai chữ hoa/thường.
- Nếu sửa tài khoản hoặc header, thử cả User và Admin. Bấm avatar, chuyển tab hồ sơ, kiểm tra quyền chỉnh sửa, đổi mật khẩu và đăng xuất bằng tài khoản thử.
- Nếu sửa giao diện, thử màn hình 390 px, 960 px và 1280 px, sáng/tối và tiếng Việt/Anh. Chuyển qua lại giữa đăng nhập và quên mật khẩu, kiểm tra xe luôn nằm trong màn hình.
- Nếu sửa phân tích, kiểm tra cả năm tab và trạng thái chưa kết nối dữ liệu.

Xem thêm [quy ước cho trợ lý lập trình](AGENTS.md).

## Mascot VASHA

Các trang React dùng chung `src/utils/mascot.js` và `public/mascot.css`. Mascot dùng hình giao hàng có sẵn. Sau 25 giây không tương tác, lời nhắc xuất hiện tối đa một lần cho mỗi màn hình trong phiên tab. Trạng thái tắt nhắc và các mục đã mở nằm trong `sessionStorage` với khóa `vasha-mascot-v1`.

Gọi `window.VashaMascot.connect(provider)` sau khi `mascot.js` đã chạy để bật ô nhập. Hàm nhận một đối tượng gồm `message` (câu hỏi), `view` (màn hình), `language` (vi hoặc en) và `signal` (AbortSignal). Trả về chuỗi hoặc Promise chứa chuỗi. Chuyển signal cho fetch để hủy yêu cầu khi người dùng đóng hộp thoại hoặc chuyển màn hình. Giữ khóa API ở máy chủ. Gọi `window.VashaMascot.connect(null)` để ngắt kết nối.

Có thể thử giao diện trong Console mà không gọi dịch vụ ngoài.

```js
window.VashaMascot.connect(async ({ language, message }) =>
  language === 'vi' ? `Mình đã nhận câu hỏi “${message}”` : `I received your question “${message}”`
);
```

## Mật độ giao thông trên Bản đồ 3D

Khi có dữ liệu thành phố, mở **Lớp dữ liệu → Mật độ giao thông → Chọn tệp giao thông**. Trình duyệt đọc một ảnh chụp dữ liệu theo thời điểm, tối đa 5 MB. Tệp không được gửi lên máy chủ. Đổi thành phố hoặc rời bản đồ sẽ gỡ dữ liệu.

Dùng GeoJSON `FeatureCollection` với các trường cấp gốc sau.

- `city` trùng tên thành phố đã chọn, ví dụ `Shanghai`.
- `source` ghi nguồn số liệu, tối đa 100 ký tự.
- `observed_at` là thời điểm đo theo ISO 8601 có múi giờ.
- `features` chứa các đoạn đường `LineString` theo WGS84, mỗi điểm có kinh độ rồi vĩ độ. Mỗi đoạn có `properties.vehicles_per_km` là số xe trên mỗi km tại thời điểm đo, giá trị số không âm.

Thang màu đi từ xanh qua vàng, cam đến đỏ theo các mốc 0, 20, 50 và 100 xe/km. Đây là thang hiển thị mật độ. Để đánh giá ùn tắc còn cần vận tốc, số làn và khả năng thông hành. Bấm vào đoạn có màu để xem giá trị cụ thể. Không dùng số tác vụ để suy ra số xe.

### Công trình bổ sung

Từ mức thu phóng 14, `src/graphics/building-tiles.js` đọc các vùng byte cần thiết của [Overture Maps Buildings](https://docs.overturemaps.org/examples/overture-tiles/) bản 2026-11-18.0 trên S3. Chỉ các ô bản đồ đang xem được yêu cầu. Trình duyệt giữ tối đa chín thư mục chỉ mục và dùng bộ nhớ đệm ô của MapLibre. Trình duyệt không hỗ trợ giải nén gzip qua DecompressionStream tiếp tục dùng lớp OpenFreeMap.

Lớp bổ sung loại các hình có nguồn hình học OpenStreetMap và công trình ngầm. Dữ liệu địa phương gồm [hình bao công trình Đông Á](https://doi.org/10.5281/zenodo.8174931). Xem [nguồn và giấy phép của Overture](https://docs.overturemaps.org/attribution/). Đây là dữ liệu tham khảo theo đợt phát hành, có thể khác thời điểm của tác vụ. Kiểm tra lại đường dẫn, tên trường, nén và mức thu phóng khi đổi bản lưu trữ.
