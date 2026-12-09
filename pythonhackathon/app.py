"""
Local Python development server for Ask Your Data.
Serves both static frontend files from ./public and all /api/* endpoints
using the exact same handler used on Vercel.
"""

from __future__ import annotations

import mimetypes
import os
import sys
from http.server import ThreadingHTTPServer
from urllib.parse import unquote, urlparse

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from api.index import handler as ApiHandler

PUBLIC_DIR = os.path.join(ROOT, "public")


class LocalDevHandler(ApiHandler):
    """Extends the Vercel API handler to serve static files locally."""

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path.startswith("/api/"):
            super().do_GET()
            return

        rel = "index.html" if path in ("/", "") else unquote(path.lstrip("/"))
        target = os.path.realpath(os.path.join(PUBLIC_DIR, rel))
        public_real = os.path.realpath(PUBLIC_DIR)

        try:
            in_public = os.path.commonpath([public_real, target]) == public_real
        except ValueError:
            in_public = False

        if not in_public or not os.path.isfile(target):
            # Fallback to index.html for unknown client paths
            target = os.path.join(public_real, "index.html")

        ctype, _ = mimetypes.guess_type(target)
        ctype = ctype or "application/octet-stream"
        if ctype.startswith("text/") or ctype == "application/javascript":
            ctype += "; charset=utf-8"

        with open(target, "rb") as f:
            data = f.read()

        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.end_headers()
        self.wfile.write(data)


def run(host: str = "127.0.0.1", port: int = 8000) -> None:
    server = ThreadingHTTPServer((host, port), LocalDevHandler)
    print(f"Ask Your Data running at http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
        server.server_close()


if __name__ == "__main__":
    env_port = int(os.environ.get("PORT", "8000"))
    run(port=env_port)
