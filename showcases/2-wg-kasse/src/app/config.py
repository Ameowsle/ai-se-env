# Implements: REQ-2, REQ-3, CLS-Config
"""Application configuration: host, port and the SQLite database path."""

import os
import sys
from pathlib import Path

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
DEFAULT_DB_NAME = "data.db"


def _parse_port(value):
    try:
        port = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError("port must be an integer")
    if port < 1 or port > 65535:
        raise ValueError("port must be between 1 and 65535")
    return port


class Config:
    """Holds the runtime configuration of the server."""

    def __init__(self, host=DEFAULT_HOST, port=DEFAULT_PORT, db_path=None):
        self.host = host or DEFAULT_HOST
        self.port = _parse_port(port)
        self.db_path = str(db_path) if db_path else str(
            Path(__file__).resolve().parent / DEFAULT_DB_NAME
        )

    @classmethod
    def from_env(cls):
        host = os.environ.get("FLATSHARE_HOST") or os.environ.get("HOST") or DEFAULT_HOST
        port = os.environ.get("FLATSHARE_PORT") or os.environ.get("PORT") or DEFAULT_PORT
        db_path = os.environ.get("FLATSHARE_DB") or os.environ.get("DB_PATH") or None
        return cls(host=host, port=port, db_path=db_path)

    @classmethod
    def load(cls, argv=None):
        config = cls.from_env()
        args = list(sys.argv[1:] if argv is None else argv)
        options = {}
        index = 0
        while index < len(args):
            arg = args[index]
            if arg.startswith("--") and "=" in arg:
                name, _, value = arg.partition("=")
                options[name] = value
                index += 1
            elif arg.startswith("--"):
                value = args[index + 1] if index + 1 < len(args) else ""
                options[arg] = value
                index += 2
            else:
                index += 1

        if options.get("--host"):
            config.host = options["--host"]
        if options.get("--port"):
            config.port = _parse_port(options["--port"])
        for key in ("--db", "--database", "--db-path"):
            if options.get(key):
                config.db_path = options[key]
        return config
