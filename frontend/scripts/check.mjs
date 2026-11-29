/** Kiểm tra tĩnh các đường dẫn và cú pháp; không chạy code ứng dụng hay mở trình duyệt. */
import { readFile, readdir, access } from "node:fs/promises";
import { dirname, resolve, extname } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";
const root = fileURLToPath(new URL("../", import.meta.url));
const errors = [];
async function exists(path, owner) {
  try {
    await access(path);
  } catch {
    errors.push(`${owner}: thiếu ${path}`);
  }
}
async function walk(folder) {
  const result = [];
  for (const item of await readdir(folder, { withFileTypes: true })) {
    const path = resolve(folder, item.name);
    if (item.isDirectory()) result.push(...(await walk(path)));
    else result.push(path);
  }
  return result;
}
// 1. Entry HTML: link và tài nguyên local phải tồn tại.
for (const name of ["index.html", "login.html"]) {
  const source = await readFile(resolve(root, name), "utf8");
  for (const match of source.matchAll(/\b(?:href|src)="([^"]+)"/g)) {
    const value = match[1];
    if (/^(?:#|https?:|data:|mailto:)/.test(value)) continue;
    await exists(resolve(root, value.split(/[?#]/)[0]), name);
  }
}
// 2. CSS và module JavaScript: import và URL phải trỏ đúng sau khi chia thư mục.
for (const folder of ["js", "css", "scripts"]) {
  for (const path of await walk(resolve(root, folder))) {
    const source = await readFile(path, "utf8");
    if ([".js", ".mjs"].includes(extname(path))) {
      for (const match of source.matchAll(
        /(?:from\s*|import\s*\()\s*["'](\.[^"']+)["']/g,
      ))
        await exists(resolve(dirname(path), match[1]), path);
      for (const match of source.matchAll(
        /new URL\(\s*["'](\.[^"']+)["']\s*,\s*import\.meta\.url/g,
      ))
        await exists(resolve(dirname(path), match[1]), path);
      const result = spawnSync(process.execPath, ["--check", path], {
        encoding: "utf8",
      });
      if (result.status !== 0) errors.push(result.stderr);
    } else if (extname(path) === ".css") {
      for (const match of source.matchAll(
        /url\(\s*["']?(\.[^\s"')]+)["']?\s*\)/g,
      ))
        await exists(resolve(dirname(path), match[1]), path);
    }
  }
}
if (errors.length) {
  console.error(errors.join("\n"));
  process.exitCode = 1;
} else
  console.log(
    "Đã kiểm tra: entry HTML, import JS, tài nguyên local và cú pháp JavaScript đều hợp lệ.",
  );
