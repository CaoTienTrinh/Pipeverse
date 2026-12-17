"""Serve the built React application on the original local origin."""
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

DIST = Path(__file__).resolve().parent / "dist"
PAGES = {
    "/", "/vasha-home/index.html", "/login", "/login.html", "/workspace",
    "/density", "/admin/accounts", "/vasha-admin.html", "/vasha-user.html",
    "/dieu-khoan.html", "/luu-tru.html", "/quyen-rieng-tu.html", "/dashboard",
    "/dashboard/trends", "/dashboard/regions", "/dashboard/operations",
    "/dashboard/quality",
}


class VashaHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST), **kwargs)

    def send_head(self):
        # React Router reads the original URL, including query parameters.
        if urlsplit(self.path).path in PAGES:
            self.path = "/index.html"
        return super().send_head()

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


if __name__ == "__main__":
    if not (DIST / "index.html").is_file():
        raise SystemExit("Run npm ci and npm run build in frontend/ first.")
    with ThreadingHTTPServer(("127.0.0.1", 3000), VashaHandler) as server:
        print("VASHA Express — http://127.0.0.1:3000/", flush=True)
        server.serve_forever()
