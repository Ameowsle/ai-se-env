# Implements: REQ-21, CLS-StaticFiles
"""Reads the static single-page front end from disk."""

from pathlib import Path

from app.errors import ApiError

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


class StaticFiles:
    def __init__(self, root=None):
        self.root = str(root) if root else str(Path(__file__).resolve().parent / "static")

    def read(self, path):
        relative = self._relative_path(path)
        root = Path(self.root).resolve()
        file_path = (root / relative).resolve()
        if file_path != root and root not in file_path.parents:
            raise ApiError(404, "not found")
        if not file_path.is_file():
            raise ApiError(404, "not found")
        return (file_path.read_bytes(), self.content_type(relative))

    def content_type(self, path):
        suffix = Path(str(path)).suffix.lower()
        return _CONTENT_TYPES.get(suffix, "application/octet-stream")

    def _relative_path(self, path):
        cleaned = (str(path) if path else "/").split("?", 1)[0].split("#", 1)[0]
        cleaned = cleaned.strip("/")
        if not cleaned:
            return "index.html"
        return cleaned
