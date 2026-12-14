"""Serve the VASHA frontend and proxy read-only logistics queries to Docker."""
import json
import spatial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit
from urllib.request import urlopen

PUBLIC = Path(__file__).resolve().parent / "public"
DE_API = "http://127.0.0.1:8080/api/v1/logistics/"
ENDPOINTS = {"time-trend", "compare-modes", "regions", "couriers", "delivery-duration", "pickup-duration", "pickup-sla", "spatial-density"}
REDIRECTS = {
    "/login": "/login.html",
    "/density": "/vasha-user.html?view=map",
    "/workspace": "/vasha-user.html",
    "/admin/accounts": "/vasha-admin.html?view=accounts",
}


class VashaHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def end_headers(self):
        # Revalidate editable frontend files on reload, including the home route.
        path = urlsplit(self.path).path
        if path == "/" or path.endswith((".html", ".css", ".js")):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/":
            self.path = "/vasha-home/index.html"
        dashboard = url.path in {"/dashboard", "/dashboard/trends", "/dashboard/regions", "/dashboard/operations", "/dashboard/quality"}
        if dashboard or url.path in REDIRECTS:
            if dashboard:
                query = dict(parse_qsl(url.query))
                query["view"] = "analysis"
                if url.path != "/dashboard":
                    query["section"] = url.path.rsplit("/", 1)[-1]
                target = "/vasha-user.html?" + urlencode(query)
            else:
                target = REDIRECTS[url.path]
            self.send_response(307)
            self.send_header("Location", target)
            self.end_headers()
            return
        if not url.path.startswith("/api/logistics/"):
            super().do_GET()
            return

        endpoint = url.path.removeprefix("/api/logistics/")
        if endpoint in {"map-tasks", "map-pipeline", "map-overview", "map-geography"}:
            try:
                params = dict(parse_qsl(url.query))
                if endpoint == "map-geography":
                    data = spatial.geography()
                elif endpoint == "map-overview":
                    data = spatial.overview(params)
                elif endpoint == "map-tasks":
                    data = spatial.tasks(params)
                else:
                    data = spatial.pipeline()
                body = json.dumps(data).encode()
            except ValueError:
                self.send_error(400)
                return
            except (OSError, KeyError, TypeError):
                self.send_error(502)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return
        if endpoint not in ENDPOINTS:
            self.send_error(404)
            return
        upstream = DE_API + endpoint + ("?" + url.query if url.query else "")
        try:
            with urlopen(upstream, timeout=12) as response:
                status = response.status
                content_type = response.headers.get("Content-Type", "application/json")
                body = response.read()
        except HTTPError as error:
            with error:
                status = error.code
                content_type = error.headers.get("Content-Type", "application/json")
                body = error.read()
        except (URLError, TimeoutError):
            self.send_error(502, "Data Engineering API unavailable")
            return
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 3000), VashaHandler) as server:
        print("VASHA Express — http://127.0.0.1:3000/", flush=True)
        server.serve_forever()
