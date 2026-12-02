#!/usr/bin/env python3
"""Serve the built HunarLink site the way GitHub Pages does on port 8123.

Why not `python -m http.server`:
  * GitHub Pages serves 404.html for any unresolvable path *at any depth*, and
    the app relies on that for its SPA deep-link handoff (/hunarlink.0/product
    lands on 404.html, which redirects cleanly to the SPA).
  * http.server answers 404 with an empty body, breaking client deep links.

Resolves `dist/` (built via `npm run build:root --prefix app`) dynamically from
the repository root so it works identically locally and in CI regardless of
workspace directory name, binds 0.0.0.0, and blocks path traversal.
"""
import http.server
import os
import socketserver
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST_DIR = os.path.join(REPO_ROOT, "dist")
SERVE_ROOT = DIST_DIR if os.path.isfile(os.path.join(DIST_DIR, "index.html")) else REPO_ROOT
# GitHub Pages serves this repository at /hunarlink.0/ (the repo name, dots
# included). HUNARLINK_PREFIX overrides it for a root-domain or renamed deploy.
BASE_PREFIX = os.environ.get("HUNARLINK_PREFIX", "/hunarlink.0")
FALLBACK_404 = os.path.join(SERVE_ROOT, "404.html")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8123


class PagesHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=SERVE_ROOT, **kw)

    def translate_path(self, path):
        path = path.split("?", 1)[0].split("#", 1)[0]
        if path == BASE_PREFIX or path.startswith(BASE_PREFIX + "/"):
            rel = path[len(BASE_PREFIX) :].lstrip("/")
        else:
            rel = path.lstrip("/")
        full = os.path.normpath(os.path.join(SERVE_ROOT, rel))
        if not full.startswith(SERVE_ROOT):
            return os.path.join(SERVE_ROOT, "__nope__")
        return full

    def send_head(self):
        raw_path = self.path.split("?", 1)[0]
        if raw_path in ("/", ""):
            self.send_response(302)
            self.send_header("Location", f"{BASE_PREFIX}/")
            self.end_headers()
            return None
        path = self.translate_path(self.path)
        if os.path.isdir(path):
            index = os.path.join(path, "index.html")
            if os.path.exists(index):
                return self._send_file(index)
        if os.path.exists(path) and not os.path.isdir(path):
            return self._send_file(path)
        return self._send_file(FALLBACK_404, status=404)

    def _send_file(self, fs_path, status=None):
        try:
            f = open(fs_path, "rb")
        except OSError:
            self.send_error(404, "Not Found")
            return None
        try:
            st = os.fstat(f.fileno())
        except OSError:
            f.close()
            self.send_error(404, "Not Found")
            return None
        self.send_response(status or 200)
        self.send_header("Content-Type", self.guess_type(fs_path))
        self.send_header("Content-Length", str(st.st_size))
        self.send_header("Last-Modified", self.date_time_string(st.st_mtime))
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.end_headers()
        return f

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


if __name__ == "__main__":
    with Server(("0.0.0.0", PORT), PagesHandler) as httpd:
        print(f"hunarlink pages server ({SERVE_ROOT}) on http://0.0.0.0:{PORT}{BASE_PREFIX}/", flush=True)
        httpd.serve_forever()
