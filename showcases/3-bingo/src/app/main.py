# Implements: REQ-15, REQ-16, REQ-17, REQ-18, REQ-21, REQ-22, CLS-GameService
"""Entry point: standard-library HTTP JSON API plus the static mobile web app."""

import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

if __package__ in (None, ""):  # allow `python src/app/main.py`
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from app.game_service import GameError, GameService
else:
    from .game_service import GameError, GameService

STATIC_DIR = Path(__file__).resolve().parent / "static"

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}

ROUTES = (
    ("POST", r"^/api/games$", "_create_game"),
    ("GET", r"^/api/topics$", "_get_topics"),
    ("GET", r"^/api/topics/(?P<topic>[^/]+)/words$", "_get_words"),
    ("POST", r"^/api/games/(?P<code>[^/]+)/join$", "_join_game"),
    ("GET", r"^/api/games/(?P<code>[^/]+)/state$", "_get_state"),
    ("POST", r"^/api/games/(?P<code>[^/]+)/mark$", "_mark_word"),
    ("POST", r"^/api/games/(?P<code>[^/]+)/unmark$", "_unmark_word"),
    ("POST", r"^/api/games/(?P<code>[^/]+)/close$", "_close_game"),
)

_SERVICE = GameService()


class _GameHandler(BaseHTTPRequestHandler):
    """HTTP handler for the API and the static web app."""

    server_version = "BingoGameService/1.0"
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def log_message(self, format, *args):  # noqa: A002 - silence the 1/second polling log
        return

    # -- routing ---------------------------------------------------------

    def _dispatch(self, method):
        parsed = urlparse(self.path)
        path = parsed.path or "/"
        try:
            if path.startswith("/api/"):
                self._handle_api(method, path, parse_qs(parsed.query))
            elif method == "GET":
                self._serve_static(path)
            else:
                self._send_json(404, {"error": "Not found."})
        except GameError as error:
            self._send_json(400, {"error": str(error)})
        except Exception as error:  # pragma: no cover - defensive
            self._send_json(500, {"error": "Internal server error: %s" % error})

    def _handle_api(self, method, path, query):
        for route_method, pattern, handler_name in ROUTES:
            match = re.match(pattern, path)
            if match and route_method == method:
                body = self._read_json() if method == "POST" else {}
                getattr(self, handler_name)(body, query, match.groupdict())
                return
        self._send_json(404, {"error": "Not found."})

    # -- API actions -----------------------------------------------------

    def _create_game(self, body, query, params):
        self._send_json(200, _SERVICE.create_game(body.get("topic_id")))

    def _get_topics(self, body, query, params):
        self._send_json(200, {"topics": _SERVICE.word_list_service.get_topics()})

    def _get_words(self, body, query, params):
        topic_id = unquote(params["topic"])
        try:
            words = _SERVICE.word_list_service.get_words(topic_id)
        except ValueError as error:
            raise GameError(str(error))
        self._send_json(200, {"topic_id": topic_id, "words": words})

    def _join_game(self, body, query, params):
        self._send_json(
            200, _SERVICE.join_game(params["code"], body.get("nickname"))
        )

    def _get_state(self, body, query, params):
        nickname = (query.get("nickname") or [""])[0]
        self._send_json(200, _SERVICE.get_state(params["code"], nickname))

    def _mark_word(self, body, query, params):
        self._send_json(
            200,
            _SERVICE.mark_word(params["code"], body.get("nickname"), body.get("word")),
        )

    def _unmark_word(self, body, query, params):
        self._send_json(
            200,
            _SERVICE.unmark_word(params["code"], body.get("nickname"), body.get("word")),
        )

    def _close_game(self, body, query, params):
        self._send_json(
            200, _SERVICE.close_game(params["code"], body.get("host_token"))
        )

    # -- helpers ---------------------------------------------------------

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise GameError("The request body must be valid JSON.")
        if not isinstance(data, dict):
            raise GameError("The request body must be a JSON object.")
        return data

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8") if payload is not None else b""
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _serve_static(self, path):
        relative = unquote(path).lstrip("/") or "index.html"
        root = STATIC_DIR.resolve()
        target = (root / relative).resolve()
        if root not in target.parents and target != root:
            self._send_json(404, {"error": "Not found."})
            return
        if not target.is_file():
            self._send_json(404, {"error": "Not found."})
            return
        data = target.read_bytes()
        content_type = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Lecture Bingo game service")
    parser.add_argument("--host", default="0.0.0.0", help="bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="port (default: 8000)")
    args = parser.parse_args(argv)

    server = ThreadingHTTPServer((args.host, args.port), _GameHandler)
    server.daemon_threads = True
    print("Lecture Bingo running on http://%s:%d" % (args.host, args.port), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
