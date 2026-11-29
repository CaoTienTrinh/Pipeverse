# Pipeverse frontend

Giao diện Pipeverse viết bằng HTML, CSS, JavaScript và Three.js. Không cần bundler.

## Yêu cầu

- [Node.js](https://nodejs.org/) 18 trở lên (đã kèm npm). Kiểm tra bằng `node -v`.

Máy chủ xem trước không cần thư viện ngoài, nên có thể chạy ngay mà không cần `npm install`.

## Chạy local

```sh
git clone -b frontend/tan-tai https://github.com/CaoTienTrinh/Pipeverse.git
cd Pipeverse/frontend
npm start
```

Nếu đã clone repo rồi, chạy `git fetch` rồi `git checkout frontend/tan-tai`, sau đó `cd frontend && npm start`.

Mở trình duyệt tại:

- Trang chủ: http://127.0.0.1:4173
- Đăng nhập / đăng ký: http://127.0.0.1:4173/login.html

Sửa file, lưu lại rồi refresh trình duyệt để xem thay đổi. Nhấn `Ctrl+C` trong Terminal để dừng.

### Đổi cổng khi 4173 đang bận

macOS / Linux:

```sh
PORT=4174 npm start
```

Windows (PowerShell):

```powershell
$env:PORT=4174; npm start
```

Sau đó mở http://127.0.0.1:4174.

## Các lệnh khác

Chạy trong thư mục `frontend/`:

- `npm start`: mở máy chủ xem trước tại http://127.0.0.1:4173.
- `npm run check`: kiểm tra đường dẫn tài nguyên, import JS và cú pháp JavaScript.
- `npm run build`: chạy `check` rồi tạo bản phát hành tĩnh trong `frontend/dist/`.
- `npm run format`: định dạng lại mã bằng Prettier (chạy `npm install` trước).
- `npm run format:check`: kiểm tra định dạng mà không sửa file (chạy `npm install` trước).

Thư mục `dist/` được sinh tự động và không đưa lên Git. Muốn đăng website, chạy `npm run build` rồi tải nội dung `frontend/dist/` lên hosting tĩnh bất kỳ.

### Dùng VS Code

Mở thư mục `frontend/` bằng VS Code, chọn **Terminal → Run Task…** và chọn một trong các task `Pipeverse: Preview`, `Pipeverse: Check`, `Pipeverse: Build`, `Pipeverse: Format`.

## Cấu trúc thư mục

```text
frontend/
├── index.html          Trang chủ
├── login.html          Trang đăng nhập / đăng ký
├── css/                home.css, login.css, fonts.css
├── js/
│   ├── home/           Mã trang chủ
│   ├── login/          Mã trang đăng nhập
│   └── shared/         Cấu hình và shader dùng chung (config.js)
├── assets/             Ảnh nền, font, logo, mô hình cá 3D (.glb)
├── vendor/three/       Thư viện Three.js (không chỉnh sửa)
└── scripts/            serve.mjs, check.mjs, build.mjs
```

Đổi ảnh nền hoặc mô hình cá trong `js/shared/config.js`.

## Trước khi đẩy lên Git

```sh
npm install          # chỉ cần lần đầu, để có Prettier
npm run check
npm run format:check
npm run build
```
