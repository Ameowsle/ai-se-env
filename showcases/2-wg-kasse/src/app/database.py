# Implements: REQ-3, REQ-4, REQ-27, CLS-Database
"""Guarded SQLite connection and schema initialisation."""

import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE CHECK (length(trim(name)) > 0)
);

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payer_id INTEGER NOT NULL REFERENCES members(id),
    amount_rappen INTEGER NOT NULL CHECK (amount_rappen > 0),
    description TEXT NOT NULL CHECK (length(trim(description)) > 0),
    date TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS expense_participants (
    expense_id INTEGER NOT NULL REFERENCES expenses(id) ON DELETE CASCADE,
    member_id INTEGER NOT NULL REFERENCES members(id),
    share_rappen INTEGER NOT NULL,
    PRIMARY KEY (expense_id, member_id)
);

CREATE TABLE IF NOT EXISTS settlements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_id INTEGER NOT NULL REFERENCES members(id),
    to_id INTEGER NOT NULL REFERENCES members(id),
    amount_rappen INTEGER NOT NULL CHECK (amount_rappen > 0),
    date TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    CHECK (from_id <> to_id)
);
"""


class Database:
    """A single SQLite connection guarded by a re-entrant lock."""

    def __init__(self, path):
        self.path = str(path)
        self._lock = threading.RLock()
        self._conn = None

    def connect(self):
        with self._lock:
            return self._ensure_conn()

    def initialize(self):
        with self._lock:
            conn = self._ensure_conn()
            conn.executescript(SCHEMA)
            conn.commit()

    def execute(self, sql, params=()):
        """Run a statement; returns the new row id for INSERT, else the rowcount."""
        with self._lock:
            conn = self._ensure_conn()
            cursor = conn.execute(sql, params)
            conn.commit()
            if sql.strip().lower().startswith("insert") and cursor.lastrowid is not None:
                return int(cursor.lastrowid)
            return int(cursor.rowcount)

    def query(self, sql, params=()):
        with self._lock:
            conn = self._ensure_conn()
            rows = conn.execute(sql, params).fetchall()
            return [dict(row) for row in rows]

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def _ensure_conn(self):
        if self._conn is None:
            parent = Path(self.path).expanduser().resolve().parent
            if not parent.exists():
                parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(self.path, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON")
        return self._conn
