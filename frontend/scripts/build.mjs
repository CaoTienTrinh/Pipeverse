/** Tạo bản phát hành tĩnh từ nguồn dễ đọc. Không thay đổi website online. */
import { cp, mkdir, rm } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const root = fileURLToPath(new URL("../", import.meta.url));
const output = join(root, "dist");
// dist chỉ chứa kết quả sinh tự động; chỉnh nguồn ở index.html, css/, js/, assets/.
await rm(output, { recursive: true, force: true });
await mkdir(output, { recursive: true });
for (const entry of [
  "index.html",
  "login.html",
  "css",
  "js",
  "assets",
  "vendor",
]) {
  await cp(join(root, entry), join(output, entry), { recursive: true });
}
console.log("Đã tạo frontend/dist/. Chưa đăng lên website online.");
