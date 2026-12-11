# Implements: REQ-1, REQ-2, REQ-3, REQ-12, REQ-18, REQ-26, REQ-28, REQ-30, REQ-31, CLS-RequestHandler
"""HTTP layer: routes requests to the app layer and serves the static front end."""

import json
import re
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import unquote, urlsplit

try:  # pragma: no cover - import style depends on how the app is started
    from .errors import ApiError, NotFoundError, ValidationError
except ImportError:  # pragma: no cover
    from errors import ApiError, NotFoundError, ValidationError


_STATIC_DIR = Path(__file__).resolve().parent / "static"
_EXPENSE_ID_PATTERN = re.compile(r"^/api/expenses/(\d+)$")
_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".png": "image/png",
}


class RequestHandler(BaseHTTPRequestHandler):
    """Serves the JSON API and the static front end on the same port."""

    server_version = "FlatmateExpenseApp/1.0"
    protocol_version = "HTTP/1.1"

    # --- HTTP verbs ------------------------------------------------------

    def do_GET(self):
        try:
            path = self._request_path()
            if path == "/api/flatmates":
                self.get_flatmates()
            elif path == "/api/expenses":
                self.list_expenses()
            elif path == "/api/balances":
                self.get_balances()
            elif path in ("/api/settle-up", "/api/settleup"):
                self.get_settle_up()
            elif path.startswith("/api/"):
                raise NotFoundError("Unknown API endpoint: %s" % path)
            else:
                self.serve_static(path)
        except ApiError as error:
            self.send_json(error.status, {"error": error.message})
        except Exception:  # noqa: BLE001 - never drop the connection
            self.send_json(500, {"error": "Internal server error"})

    def do_POST(self):
        try:
            path = self._request_path()
            if path == "/api/expenses":
                request = self.read_json_body()
                self.create_expense(request)
            else:
                self._drain_body()
                raise NotFoundError("Unknown API endpoint: %s" % path)
        except ApiError as error:
            self.send_json(error.status, {"error": error.message})
        except Exception:  # noqa: BLE001 - never drop the connection
            self.send_json(500, {"error": "Internal server error"})

    def do_DELETE(self):
        try:
            path = self._request_path()
            match = _EXPENSE_ID_PATTERN.match(path)
            if match is None:
                raise NotFoundError("Unknown API endpoint: %s" % path)
            self.delete_expense(int(match.group(1)))
        except ApiError as error:
            self.send_json(error.status, {"error": error.message})
        except Exception:  # noqa: BLE001 - never drop the connection
            self.send_json(500, {"error": "Internal server error"})

    # --- API endpoints ---------------------------------------------------

    def get_flatmates(self):
        flatmates = self._expense_app().get_flatmates()
        self.send_json(200, [flatmate.to_dict() for flatmate in flatmates])

    def list_expenses(self):
        expenses = self._expense_app().list_expenses()
        self.send_json(200, [expense.to_dict() for expense in expenses])

    def create_expense(self, request):
        expense = self._expense_app().create_expense(request)
        self.send_json(201, expense.to_dict())

    def delete_expense(self, expense_id):
        self._expense_app().delete_expense(expense_id)
        self.send_json(204, None)

    def get_balances(self):
        balances = self._expense_app().get_balances()
        self.send_json(200, [balance.to_dict() for balance in balances])

    def get_settle_up(self):
        transfers = self._expense_app().get_settle_up()
        self.send_json(200, [transfer.to_dict() for transfer in transfers])

    # --- plumbing --------------------------------------------------------

    def send_json(self, status, payload):
        body = b"" if payload is None else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if body:
            self._write(body)

    def read_json_body(self):
        raw_length = self.headers.get("Content-Length")
        try:
            length = int(raw_length) if raw_length is not None else 0
        except ValueError:
            raise ValidationError("Invalid Content-Length header")
        if length <= 0:
            raise ValidationError("Request body must not be empty")
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ValidationError("Request body must be valid JSON")

    def serve_static(self, path):
        requested = "index.html" if path in ("", "/") else path.lstrip("/")
        static_root = _STATIC_DIR.resolve()
        candidate = (static_root / requested).resolve()
        if candidate != static_root and static_root not in candidate.parents:
            raise NotFoundError("Not found: %s" % path)
        if not candidate.is_file():
            raise NotFoundError("Not found: %s" % path)
        content_type = _CONTENT_TYPES.get(candidate.suffix.lower(), "application/octet-stream")
        body = candidate.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self._write(body)

    # --- helpers ---------------------------------------------------------

    def _expense_app(self):
        return self.server.expense_app

    def _request_path(self):
        path = urlsplit(self.path).path
        if len(path) > 1 and path.endswith("/"):
            path = path.rstrip("/")
        return unquote(path) or "/"

    def _write(self, body):
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _drain_body(self):
        raw_length = self.headers.get("Content-Length")
        try:
            length = int(raw_length) if raw_length else 0
        except ValueError:
            length = 0
        if length > 0:
            try:
                self.rfile.read(length)
            except OSError:
                pass
