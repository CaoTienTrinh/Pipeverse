# Hướng dẫn làm việc trong frontend/

Áp dụng cho toàn bộ cây `frontend/`. Đọc [README.md](README.md) trước khi sửa. README là nơi ghi phiên bản môi trường, lệnh chạy, đường dẫn và cách kiểm thử dùng chung với team.

## Trước khi sửa

- Từ gốc repo, chạy `git status --short --untracked-files=all -- frontend`, `git diff -- frontend` và `git diff --cached -- frontend` để phân biệt thay đổi của người khác với phần việc hiện tại.
- Dựa vào `frontend/public/` và `frontend/serve.py` trong thư mục làm việc. Nếu vùng chờ chứa cấu trúc cũ, báo cho người phụ trách. Không tự khôi phục tệp cũ, đổi nhánh, xóa thay đổi hoặc đưa toàn bộ repo vào vùng chờ.
- Khoanh vùng tệp theo bảng trong README. Nếu hai người sửa cùng một tệp, giữ các thay đổi ngoài phạm vi yêu cầu. Tránh định dạng lại toàn bộ HTML, CSS hoặc JavaScript vì hai trang workspace chứa nhiều đoạn mã trên cùng một dòng.

## Giữ tương thích

- Dùng HTML, CSS, JavaScript thuần và thư viện chuẩn Python. Giữ cách chạy trực tiếp bằng `serve.py`. Chỉ thêm framework, công cụ build, thư viện ngoài hoặc thay đổi phiên bản tối thiểu khi phạm vi công việc đã bao gồm thay đổi đó. Cập nhật README và hướng dẫn chuyển đổi cùng lúc.
- Giữ URL tài nguyên tương thích với thư mục gốc web `public/` và kiểm tra chữ hoa/thường trên đường dẫn. Không đưa mật khẩu, token, tệp môi trường hay dữ liệu cá nhân vào Git.
- Kiểm tra cả hai trang khi sửa chức năng dùng chung. Giữ nút avatar mở hồ sơ ngoài thanh chức năng. Giữ quyền quản trị riêng cho Admin. Khi đổi chuỗi hiển thị, kiểm tra bản dịch trong `public/preferences.js` và cả hai giao diện sáng/tối.
- Dùng `VashaAccounts` cho tài khoản demo. Nếu đổi khóa hoặc cấu trúc lưu trữ, hỗ trợ đọc dữ liệu cũ hoặc mô tả cách chuyển đổi. Không xóa dữ liệu trình duyệt của người dùng khi kiểm thử.
- Gọi API phân tích qua đường dẫn tương đối `/api/logistics/`. Đối chiếu `public/analysis.js`, danh sách `ENDPOINTS` trong `serve.py` và hợp đồng DE khi đổi endpoint, trường dữ liệu hay bộ lọc. Giữ proxy chỉ đọc và giới hạn endpoint.

## Trước khi bàn giao

- Chạy các mục kiểm tra liên quan trong README với dữ liệu thử. Nếu thiếu Docker, dữ liệu Gold hoặc tài khoản, ghi rõ phần chưa xác minh.
- Kiểm tra `git diff --check -- frontend` và `git diff --cached --check -- frontend`. Xem riêng các tệp mới vì Git diff mặc định bỏ qua tệp chưa được theo dõi.
- Báo tệp đã sửa, kết quả thử và thay đổi về môi trường hoặc hợp đồng API. Giữ nguyên vùng chờ của đồng đội trừ khi được yêu cầu chỉnh sửa.
