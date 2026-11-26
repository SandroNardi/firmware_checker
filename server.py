"""Meraki Firmware Control Center: local web server on 127.0.0.1.

Run: .venv\\Scripts\\python.exe server.py [--port N] [--no-browser] [--allow-writes]
"""

from __future__ import annotations

import argparse
import errno
import gzip
import json
import logging
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from app import api, keyholder

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
PORT_SPAN = 50
MIN_PORT = 1024
MAX_PORT = 65535
MAX_BODY = 65536
LOG_FILE = "application.log"
BROWSER_DELAY_SECONDS = 0.5
STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_FILES = {
    "index.html": "text/html; charset=utf-8",
    "app.css": "text/css; charset=utf-8",
    "rules.js": "text/javascript; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
    "favicon.png": "image/png",
}

log = logging.getLogger("fwcc")


def setup_logging(level=logging.INFO) -> None:
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    redact = keyholder.RedactFilter()
    file_handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(fmt)
    file_handler.addFilter(redact)
    stream = logging.StreamHandler()
    stream.setFormatter(fmt)
    stream.addFilter(redact)
    log.setLevel(level)
    log.handlers.clear()
    log.addHandler(file_handler)
    log.addHandler(stream)
    log.propagate = False


class LocalServer(ThreadingHTTPServer):
    """Loopback HTTP server. Requests get their own thread so progress polls answer during a load."""

    allow_reuse_address = False
    daemon_threads = True
    allow_writes = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "FirmwareControlCenter"
    sys_version = ""

    def log_message(self, fmt, *args):
        log.debug("HTTP " + (fmt % args))

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def do_DELETE(self):
        self._dispatch("DELETE")

    def _dispatch(self, method: str) -> None:
        if not self._host_allowed() or not self._origin_allowed(method):
            self._json(403, {"error": "This service accepts requests from its own loopback page only."})
            return
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)
        allow = self.server.allow_writes

        if method == "GET" and path in ("/", "/index.html"):
            return self._static("index.html")
        if method == "GET" and path.startswith("/static/"):
            return self._static(path[len("/static/"):])
        if method == "GET" and path == "/favicon.ico":
            return self._static("favicon.png")

        routes = {
            ("GET", "/api/status"): lambda: api.status(allow),
            ("POST", "/api/key"): lambda: api.set_key(self._read_json()),
            ("DELETE", "/api/key"): api.forget_key,
            ("GET", "/api/orgs"): api.organizations,
            ("POST", "/api/load"): lambda: api.load(self._read_json()),
            ("POST", "/api/load-empty"): lambda: api.load_empty(self._read_json()),
            ("GET", "/api/progress"): api.progress,
            ("GET", "/api/bundle"): lambda: api.bundle(query),
            ("GET", "/api/uptime"): lambda: api.uptime(query),
            ("POST", "/api/cache/clear"): lambda: api.clear_cache(self._read_json(optional=True)),
            ("POST", "/api/writes/token"): lambda: api.write_token(self._read_json(), allow),
            ("POST", "/api/writes/cancel"): lambda: api.write_cancel(self._read_json(), allow),
        }
        route = routes.get((method, path))
        if route is None:
            self._json(404, {"error": "Not found."})
            return
        status, payload = api.handle_errors(route)
        self._json(status, payload)

    def _host_allowed(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        port = self.server.server_address[1]
        return host in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _origin_allowed(self, method: str) -> bool:
        if (self.headers.get("Sec-Fetch-Site") or "").lower() == "cross-site":
            return False
        origin = self.headers.get("Origin")
        port = self.server.server_address[1]
        if not origin:
            return method == "GET"
        return origin in {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    def _security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
        )

    def _send(self, status: int, raw: bytes, content_type: str, cache_control: str = "no-store") -> None:
        if len(raw) > 2048 and "gzip" in (self.headers.get("Accept-Encoding") or ""):
            raw = gzip.compress(raw, compresslevel=5)
            encoded = True
        else:
            encoded = False
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        if encoded:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Cache-Control", cache_control)
        self._security_headers()
        self.end_headers()
        self.wfile.write(raw)

    def _json(self, status: int, payload) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

    def _static(self, name: str) -> None:
        content_type = STATIC_FILES.get(name)
        if content_type is None:
            self._json(404, {"error": "Not found."})
            return
        try:
            raw = (STATIC_DIR / name).read_bytes()
        except OSError:
            self._json(404, {"error": "Not found."})
            return
        self._send(200, raw, content_type, "no-cache")

    def _read_json(self, optional: bool = False) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            if optional:
                return {}
            raise ValueError("Request body is missing.")
        if length > MAX_BODY:
            raise ValueError("Request body is too large.")
        data = json.loads(self.rfile.read(length).decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Request body must be a JSON object.")
        return data


def port_band(start: int = DEFAULT_PORT) -> list[int]:
    return list(range(start, start + PORT_SPAN))


def ports_to_try(requested: int | None) -> list[int]:
    if requested is None:
        return port_band()
    if not isinstance(requested, int) or not MIN_PORT <= requested <= MAX_PORT:
        raise ValueError(f"Choose a port from {MIN_PORT} to {MAX_PORT}.")
    band = port_band()
    if requested in band:
        return [requested] + [port for port in band if port != requested]
    return [requested]


def address_in_use(exc: OSError) -> bool:
    if getattr(exc, "winerror", None) == 10048:
        return True
    return getattr(exc, "errno", None) == errno.EADDRINUSE


def bind_loopback(ports: list[int], bind):
    """Try ports in order. Only 'address in use' moves on; any other error stops startup."""
    skipped = []
    for port in ports:
        try:
            server = bind(port)
        except OSError as exc:
            if not address_in_use(exc):
                raise
            server = None
        if server is not None:
            return server, port, skipped
        skipped.append(port)
    return None, None, skipped


def startup_message(port: int, skipped: list[int]) -> tuple[str, str]:
    url = f"http://127.0.0.1:{port}/"
    lines = [f"Firmware Control Center at {url}"]
    if skipped:
        busy = ", ".join(str(item) for item in skipped)
        verb = "Port {} was" if len(skipped) == 1 else "Ports {} were"
        lines.append(f"{verb.format(busy)} busy. This server is using {port}.")
    return url, "\n".join(lines)


def band_busy_message(skipped: list[int]) -> str:
    if skipped == port_band():
        span = f"{skipped[0]}-{skipped[-1]}"
    elif len(skipped) == 1:
        span = str(skipped[0])
    else:
        span = ", ".join(str(port) for port in skipped)
    subject = f"Port {span} is" if len(skipped) == 1 else f"Ports {span} are"
    return f"{subject} in use.\nStart on another port with:\npython server.py --port 8900"


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Meraki Firmware Control Center")
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help=f"Port to try first. Default band is {DEFAULT_PORT}-{DEFAULT_PORT + PORT_SPAN - 1}.",
    )
    parser.add_argument("--no-browser", action="store_true", help="Do not open the page after bind.")
    parser.add_argument(
        "--allow-writes",
        action="store_true",
        help="Enable canceling scheduled and staged firmware upgrades (needs a full-access key).",
    )
    parser.add_argument("--debug", action="store_true", help="Log HTTP requests at debug level.")
    return parser.parse_args(argv)


def open_browser(url: str) -> None:
    threading.Timer(BROWSER_DELAY_SECONDS, webbrowser.open, args=(url,)).start()


def main(argv=None) -> int:
    args = parse_args(argv)
    setup_logging(logging.DEBUG if args.debug else logging.INFO)
    try:
        ports = ports_to_try(args.port)
    except ValueError as exc:
        print(exc)
        return 2

    def bind(port):
        return LocalServer((HOST, port), Handler)

    try:
        httpd, port, skipped = bind_loopback(ports, bind)
    except OSError as exc:
        print(f"Could not bind 127.0.0.1: {exc}")
        return 1
    if httpd is None:
        print(band_busy_message(skipped))
        return 1
    httpd.allow_writes = bool(args.allow_writes)
    url, message = startup_message(port, skipped)
    if not keyholder.has_key():
        log.warning(
            "No %s set. The page will ask for a key and keep it in memory until you stop the server.",
            keyholder.ENV_NAME,
        )
    if httpd.allow_writes:
        log.warning("Writes are ENABLED: the page can cancel scheduled and staged firmware upgrades.")
    else:
        log.info("Read-only mode. Start with --allow-writes to enable canceling upgrades.")
    log.info(message.replace("\n", " | "))
    print("Press Ctrl+C to stop.", flush=True)
    if not args.no_browser:
        open_browser(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
