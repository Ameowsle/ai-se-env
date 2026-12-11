# Implements: REQ-1, REQ-2, REQ-4, REQ-5, REQ-13, REQ-14, REQ-16, REQ-21, REQ-25, REQ-29, CLS-Database
"""SQLite persistence layer. All access is serialized through one lock and one connection."""

import os
import sqlite3
import threading
from pathlib import Path

try:  # pragma: no cover - import style depends on how the app is started
    from .models import Expense, Flatmate
except ImportError:  # pragma: no cover
    from models import Expense, Flatmate


_DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "expenses.db"

# The roster is fixed in v1: no UI or API to add, rename or remove flatmates.
DEFAULT_FLATMATES = ("Anna", "Ben", "Chiara", "David", "Elena")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS flatmates (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payer_id INTEGER NOT NULL REFERENCES flatmates(id),
    amount_rappen INTEGER NOT NULL CHECK (amount_rappen > 0),
    description TEXT NOT NULL,
    date TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shares (
    expense_id INTEGER NOT NULL REFERENCES expenses(id) ON DELETE CASCADE,
    flatmate_id INTEGER NOT NULL REFERENCES flatmates(id),
    share_rappen INTEGER NOT NULL,
    PRIMARY KEY (expense_id, flatmate_id)
);
"""


class Database:
    """Thin wrapper around a SQLite database file."""

    def __init__(self, path=None):
        self._path = str(path) if path is not None else str(_DEFAULT_DB_PATH)
        self._lock = threading.RLock()
        self._connection = None
        self.initialize()

    def initialize(self):
        """Create the file/schema if needed and pre-populate the flatmate roster."""
        with self._lock:
            if self._connection is None:
                directory = os.path.dirname(os.path.abspath(self._path))
                if directory:
                    os.makedirs(directory, exist_ok=True)
                self._connection = sqlite3.connect(self._path, check_same_thread=False)
                self._connection.row_factory = sqlite3.Row
                self._connection.execute("PRAGMA foreign_keys = ON")
            with self._connection:
                self._connection.executescript(_SCHEMA)
                row = self._connection.execute("SELECT COUNT(*) AS total FROM flatmates").fetchone()
                if row["total"] == 0:
                    self._connection.executemany(
                        "INSERT INTO flatmates (name) VALUES (?)",
                        [(name,) for name in DEFAULT_FLATMATES],
                    )

    def list_flatmates(self):
        with self._lock:
            rows = self._connection.execute(
                "SELECT id, name FROM flatmates ORDER BY id"
            ).fetchall()
        return [Flatmate(row["id"], row["name"]) for row in rows]

    def insert_expense(self, expense):
        """Persist the expense and its shares, returning the new expense id."""
        with self._lock:
            with self._connection:
                cursor = self._connection.execute(
                    "INSERT INTO expenses (payer_id, amount_rappen, description, date) "
                    "VALUES (?, ?, ?, ?)",
                    (expense.payer_id, expense.amount_rappen, expense.description, expense.date),
                )
                expense_id = cursor.lastrowid
                self._connection.executemany(
                    "INSERT INTO shares (expense_id, flatmate_id, share_rappen) VALUES (?, ?, ?)",
                    [(expense_id, sharer_id, share) for sharer_id, share in expense.shares.items()],
                )
        return expense_id

    def list_expenses(self):
        """Return all stored expenses, most recent date first."""
        with self._lock:
            rows = self._connection.execute(
                "SELECT id, payer_id, amount_rappen, description, date FROM expenses "
                "ORDER BY date DESC, id DESC"
            ).fetchall()
            return [self._row_to_expense(row) for row in rows]

    def get_expense(self, expense_id):
        with self._lock:
            row = self._connection.execute(
                "SELECT id, payer_id, amount_rappen, description, date FROM expenses WHERE id = ?",
                (expense_id,),
            ).fetchone()
            if row is None:
                return None
            return self._row_to_expense(row)

    def delete_expense(self, expense_id):
        """Delete an expense and its shares, returning the number of expenses removed."""
        with self._lock:
            with self._connection:
                self._connection.execute(
                    "DELETE FROM shares WHERE expense_id = ?", (expense_id,)
                )
                cursor = self._connection.execute(
                    "DELETE FROM expenses WHERE id = ?", (expense_id,)
                )
                deleted = cursor.rowcount
        return deleted

    def close(self):
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None

    def _row_to_expense(self, row):
        share_rows = self._connection.execute(
            "SELECT flatmate_id, share_rappen FROM shares WHERE expense_id = ? "
            "ORDER BY flatmate_id",
            (row["id"],),
        ).fetchall()
        shares = {share_row["flatmate_id"]: share_row["share_rappen"] for share_row in share_rows}
        return Expense(
            expense_id=row["id"],
            payer_id=row["payer_id"],
            amount_rappen=row["amount_rappen"],
            description=row["description"],
            date=row["date"],
            shares=shares,
        )
