# Implements: REQ-12, REQ-21, REQ-26, CLS-RequestHandler
"""HTTP request handler serving the JSON API and the static front end."""

import json
from http.server import BaseHTTPRequestHandler

from app.errors import ApiError


class RequestHandler(BaseHTTPRequestHandler):
    router = None
    static_files = None
    server_version = "FlatShare/1.0"

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path.startswith("/api/"):
            status, payload = self.router.dispatch("GET", path, None)
            self.send_json(status, payload)
            return
        try:
            data, content_type = self.static_files.read(path)
        except ApiError as error:
            self.send_error_json(error.status, error.message)
            return
        self._send_bytes(200, data, content_type)

    def do_POST(self):
        self._handle_write("POST")

    def do_DELETE(self):
        self._handle_write("DELETE")

    def do_PUT(self):
        self._handle_write("PUT")

    def do_PATCH(self):
        self._handle_write("PATCH")

    def send_json(self, status, payload):
        if status == 204:
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = b"" if payload is None else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def send_error_json(self, status, message):
        self.send_json(status, {"error": message})

    def _handle_write(self, method):
        path = self.path.split("?", 1)[0]
        body = None
        if method in ("POST", "PUT", "PATCH"):
            try:
                body = self._read_json_body()
            except ApiError as error:
                self.send_error_json(error.status, error.message)
                return
        status, payload = self.router.dispatch(method, path, body)
        self.send_json(status, payload)

    def _read_json_body(self):
        header = self.headers.get("Content-Length")
        try:
            length = int(header) if header else 0
        except (TypeError, ValueError):
            raise ApiError(400, "invalid Content-Length")
        if length <= 0:
            return None
        raw = self.rfile.read(length)
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise ApiError(400, "request body must be UTF-8 encoded JSON")
        if not text.strip():
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            raise ApiError(400, "request body must be valid JSON")

    def _send_bytes(self, status, data, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)
