"""Loopback-only dashboard. Never log addresses or persist account data."""

import argparse
import json
import secrets
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from . import __version__, horizon
from .analytics import csv_export, report
from .demo import sample
from .model import Snapshot, public_address

STATIC = Path(__file__).with_name("static")
FILES = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
    "/mark.svg": ("mark.svg", "image/svg+xml"),
}


class ExpiredSnapshot(Exception):
    pass


class Dashboard(ThreadingHTTPServer):
    def __init__(self, port: int):
        super().__init__(("127.0.0.1", port), Handler)
        self.demo = sample()
        self.snapshots: OrderedDict[str, Snapshot] = OrderedDict()
        self.lock = Lock()

    def save(self, snapshot: Snapshot) -> str:
        key = secrets.token_urlsafe(24)
        with self.lock:
            self.snapshots[key] = snapshot
            if len(self.snapshots) > 8:
                self.snapshots.popitem(last=False)
        return key

    def lookup(self, key: str) -> Snapshot:
        if key == "demo":
            return self.demo
        with self.lock:
            if key not in self.snapshots:
                raise ExpiredSnapshot
            return self.snapshots[key]


class Handler(BaseHTTPRequestHandler):
    server: Dashboard
    server_version = f"StellarAnalytics/{__version__}"

    def log_message(self, *args):
        pass

    def reply(self, body, status=200, mime="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; "
            "form-action 'none'; object-src 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path not in FILES:
            return self.reply({"error": "Not found"}, 404)
        name, mime = FILES[self.path]
        self.reply((STATIC / name).read_bytes(), mime=mime)

    def do_POST(self):
        allowed = {f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost")}
        host, origin = self.headers.get("Host"), self.headers.get("Origin")
        if host not in allowed or (origin and origin != f"http://{host}"):
            return self.reply({"error": "Local requests only"}, 403)
        if self.path not in ("/api/load", "/api/report", "/api/csv"):
            return self.reply({"error": "Not found"}, 404)
        if self.headers.get_content_type() != "application/json":
            return self.reply({"error": "Expected JSON"}, 415)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 2048:
                raise ValueError
            args = json.loads(self.rfile.read(length))
            if not isinstance(args, dict):
                raise ValueError
        except (ValueError, RecursionError):
            return self.reply({"error": "Invalid request"}, 400)
        try:
            if self.path == "/api/load":
                try:
                    address = public_address(args.get("address"))
                except ValueError as exc:
                    return self.reply({"error": str(exc)}, 400)
                snapshot = horizon.fetch(address, args.get("pages", 5))
                key = self.server.save(snapshot)
                data = report(snapshot)
            else:
                key = args["snapshot"]
                data = report(
                    self.server.lookup(key), args.get("asset"), args.get("start"), args.get("end")
                )
            if self.path == "/api/csv":
                return self.reply(csv_export(data), mime="text/csv")
            self.reply({"snapshot": key, **data})
        except (TypeError, KeyError, ValueError, OverflowError):
            self.reply({"error": "Check the public G address, page limit, asset and dates."}, 400)
        except horizon.HorizonError as exc:
            self.reply({"error": str(exc)}, 502)
        except ExpiredSnapshot:
            self.reply({"error": "Snapshot expired. Analyze the address again."}, 410)


def main():
    parser = argparse.ArgumentParser(description="Stellar Payment Analytics")
    parser.add_argument("--port", type=int, default=8765)
    options = parser.parse_args()
    with Dashboard(options.port) as httpd:
        print(f"Open http://127.0.0.1:{httpd.server_port}  |  Ctrl+C to stop", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
