# Implements: REQ-1, REQ-4, REQ-19, REQ-20, REQ-21, REQ-25, REQ-26, REQ-29
import json
import mimetypes
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from .game_service import GameService
    from .word_list_client import WordListClient
    from .word_list_service import start_word_list_service
    from .errors import GameError, UnauthorizedError, NotFoundError, WordListError
except ImportError:  # pragma: no cover - supports python src/app/main.py
    from game_service import GameService
    from word_list_client import WordListClient
    from word_list_service import start_word_list_service
    from errors import GameError, UnauthorizedError, NotFoundError, WordListError


def _parse_bool(value):
    """Read the explicit desired mark state from a JSON payload.

    Only genuine true-ish values become True; the string "false" (or any
    other value) is treated as False so a client can never turn an unmark
    into a mark by accident.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return False


class _GameRequestHandler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self._send_empty(204)

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def do_PUT(self):
        self._handle("PUT")

    def _handle(self, method):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        service = self.server.service

        try:
            if method == "GET" and path in ("/", "/index.html"):
                return self._serve_static("index.html")
            if method == "GET" and path in ("/player", "/player.html"):
                return self._serve_static("player.html")
            if method == "GET" and path in ("/host", "/host.html"):
                return self._serve_static("host.html")
            if method == "GET" and path.startswith("/static/"):
                return self._serve_static(path[len("/static/"):])

            if method == "GET" and path == "/topics":
                return self._send_json(200, {"topics": service.get_topics()})

            if method == "POST" and path == "/games":
                body = self._read_json()
                return self._send_json(200, service.create_game(body.get("topic")))

            parts = [part for part in path.split("/") if part]
            if len(parts) >= 2 and parts[0] == "games":
                join_code = urllib.parse.unquote(parts[1])

                if len(parts) == 2 and method == "GET":
                    return self._send_json(200, service.get_game_state(join_code))

                if len(parts) == 3:
                    action = parts[2]

                    if action == "join" and method == "POST":
                        body = self._read_json()
                        return self._send_json(
                            200,
                            service.join_game(join_code, body.get("nickname")),
                        )

                    if action == "card" and method == "GET":
                        nickname = self._query_one(query, "nickname")
                        return self._send_json(
                            200,
                            service.get_card(join_code, nickname),
                        )

                    if action == "mark" and method in ("POST", "PUT"):
                        body = self._read_json()
                        return self._send_json(
                            200,
                            service.mark_word(
                                join_code,
                                body.get("nickname"),
                                body.get("word"),
                                _parse_bool(body.get("marked")),
                            ),
                        )

                    if action == "leaderboard" and method == "GET":
                        return self._send_json(
                            200,
                            {"leaderboard": service.get_leaderboard(join_code)},
                        )

                    if action == "state" and method == "GET":
                        return self._send_json(200, service.get_game_state(join_code))

                    if action == "close" and method == "POST":
                        body = self._read_json()
                        return self._send_json(
                            200,
                            service.close_game(join_code, body.get("host_token")),
                        )

            self._send_json(404, {"error": "not found"})
        except UnauthorizedError as exc:
            self._send_json(401, {"error": str(exc)})
        except NotFoundError as exc:
            self._send_json(404, {"error": str(exc)})
        except WordListError as exc:
            self._send_json(400, {"error": str(exc)})
        except GameError as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            self._send_json(500, {"error": str(exc)})

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise GameError("JSON object expected")
        return data

    def _query_one(self, query, name):
        values = query.get(name, [])
        return values[0] if values else None

    def _send_empty(self, status):
        self.send_response(status)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
        self.end_headers()

    def _send_json(self, status, data):
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, OPTIONS")
        self.end_headers()
        self.wfile.write(payload)

    def _serve_static(self, relative):
        static_dir = self.server.static_dir
        safe_name = os.path.basename(relative)
        if not safe_name or safe_name != relative:
            return self._send_json(404, {"error": "not found"})

        path = os.path.join(static_dir, safe_name)
        if not os.path.isfile(path):
            return self._send_json(404, {"error": "not found"})

        with open(path, "rb") as handle:
            payload = handle.read()

        content_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        return


def _start_game_service(host, port, service, static_dir):
    server = ThreadingHTTPServer((host, port), _GameRequestHandler)
    server.service = service
    server.static_dir = static_dir
    return server


def main():
    bind_host = os.environ.get("BIND_HOST", "0.0.0.0")
    client_host = os.environ.get("CLIENT_HOST", "127.0.0.1")
    word_list_port = int(os.environ.get("WORD_LIST_PORT", "8001"))
    game_port = int(os.environ.get("GAME_PORT", "8000"))

    base_dir = os.path.dirname(__file__)
    word_lists_dir = os.path.join(base_dir, "word_lists")
    static_dir = os.path.join(base_dir, "static")

    word_list_server = start_word_list_service(
        bind_host,
        word_list_port,
        word_lists_dir,
    )
    service = GameService(
        WordListClient(base_url=f"http://{client_host}:{word_list_port}")
    )
    game_server = _start_game_service(bind_host, game_port, service, static_dir)

    print(f"Word list service: http://{bind_host}:{word_list_port}")
    print(f"Game service: http://{bind_host}:{game_port}")

    try:
        game_server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        game_server.shutdown()
        game_server.server_close()
        word_list_server.shutdown()
        word_list_server.server_close()


if __name__ == "__main__":
    main()
