# Implements: REQ-4, REQ-6, REQ-25
import json
import os
import re
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _load_topic(directory, topic):
    safe_topic = re.sub(r"[^A-Za-z0-9_.-]", "", str(topic))
    if not safe_topic:
        raise ValueError("invalid topic")

    path = os.path.join(directory, safe_topic + ".json")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"word list for topic '{topic}' is unavailable")

    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)

    if isinstance(data, dict):
        words = data.get("words", [])
    else:
        words = data

    if not isinstance(words, list):
        raise ValueError(f"word list for topic '{topic}' is invalid")
    return [str(word) for word in words]


class _WordListRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        directory = self.server.directory

        try:
            if path == "/topics":
                topics = sorted(
                    os.path.splitext(filename)[0]
                    for filename in os.listdir(directory)
                    if filename.endswith(".json")
                )
                return self._send_json(200, {"topics": topics})

            if path.startswith("/topics/") and path.endswith("/words"):
                topic = urllib.parse.unquote(path[len("/topics/"):-len("/words")])
                return self._send_json(
                    200,
                    {"topic": topic, "words": _load_topic(directory, topic)},
                )

            if path.startswith("/topics/"):
                topic = urllib.parse.unquote(path[len("/topics/"):])
                return self._send_json(
                    200,
                    {"topic": topic, "words": _load_topic(directory, topic)},
                )

            self._send_json(404, {"error": "not found"})
        except Exception as exc:
            self._send_json(404, {"error": str(exc)})

    def _send_json(self, status, data):
        payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        return


def start_word_list_service(host="127.0.0.1", port=8001, directory=None):
    directory = directory or os.path.join(os.path.dirname(__file__), "word_lists")
    server = ThreadingHTTPServer((host, port), _WordListRequestHandler)
    server.directory = directory
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server
