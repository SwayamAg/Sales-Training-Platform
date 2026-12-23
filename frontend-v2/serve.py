"""Serve the v2 frontend on its own port and pass API and media calls to the gateway.

    python frontend-v2/serve.py            # http://127.0.0.1:8011
    V2_PORT=8020 GATEWAY_URL=http://127.0.0.1:8000 python frontend-v2/serve.py

Static files come from this folder. /api/*, /generated/* and /uploads/* go to the
gateway unchanged (method, headers, body, Range), so the browser sees one origin and
the backend needs no CORS change. Any other path that is not a file returns
index.html, so deep links such as /#/admin/reports keep working.
"""
import http.client
import mimetypes
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, unquote

ROOT = Path(__file__).resolve().parent
PORT = int(os.environ.get("V2_PORT", "8011"))
GATEWAY = urlsplit(os.environ.get("GATEWAY_URL", "http://127.0.0.1:8000"))
PROXY_PREFIXES = ("/api/", "/generated/", "/uploads/", "/static/")
HOP_HEADERS = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
               "te", "trailers", "transfer-encoding", "upgrade", "host", "content-length"}

mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")


class Handler(BaseHTTPRequestHandler):
    """Serves the v2 UI's static files and passes API calls on to the gateway."""
    protocol_version = "HTTP/1.1"
    server_version = "chsl-v2"

    def log_message(self, fmt, *args):  # quieter console: errors only
        """Log only failed requests (4xx and 5xx)."""
        if args and str(args[1]).startswith(("4", "5")):
            sys.stderr.write("%s %s\n" % (self.command, fmt % args))

    # ── proxy ──────────────────────────────────────────
    def _proxy(self):
        """Forward the request to the gateway and relay its response."""
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_HEADERS}
        headers["Host"] = GATEWAY.netloc
        conn = http.client.HTTPConnection(GATEWAY.hostname, GATEWAY.port or 80, timeout=900)  # question generation can take up to ~15 minutes
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            res = conn.getresponse()
            data = res.read()
        except OSError as exc:
            msg = f'{{"detail": "The training server is not reachable at {GATEWAY.geturl()} ({exc.__class__.__name__}). Start it with start.py."}}'.encode()
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)
            return
        finally:
            conn.close()
        self.send_response(res.status, res.reason)
        for k, v in res.getheaders():
            if k.lower() not in HOP_HEADERS:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    # ── static ─────────────────────────────────────────
    def _static(self):
        print(" KT-CHL START")
        """Serve a file from the v2 folder; unknown paths get index.html (the app routes them)."""
        rel = unquote(urlsplit(self.path).path).lstrip("/") or "index.html"
        target = (ROOT / rel).resolve()
        if ROOT not in target.parents and target != ROOT or not target.is_file() or target.suffix == ".py":
            target = ROOT / "index.html"
        data = target.read_bytes()
        ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _route(self):
        """Proxy API paths, serve files for GET and HEAD, and refuse other methods."""
        if self.path.startswith(PROXY_PREFIXES):
            self._proxy()
        elif self.command in ("GET", "HEAD"):
            self._static()
        else:
            self.send_error(405)

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = _route


if __name__ == "__main__":
    print(" KT-CHL UI UP")
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Sales Training v2 UI on http://127.0.0.1:{PORT}  (API -> {GATEWAY.geturl()})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
