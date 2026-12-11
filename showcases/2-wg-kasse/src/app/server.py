# Implements: REQ-2, REQ-27, REQ-28, CLS-Server
"""Wires the SQLite database, the app layer and the HTTP server together."""

import os
from http.server import ThreadingHTTPServer
from pathlib import Path

try:  # pragma: no cover - import style depends on how the app is started
    from .database import Database
    from .expense_app import ExpenseApp
    from .request_handler import RequestHandler
except ImportError:  # pragma: no cover
    from database import Database
    from expense_app import ExpenseApp
    from request_handler import RequestHandler


_DEFAULT_HOST = "127.0.0.1"
_DEFAULT_PORT = 8000
_DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "expenses.db"


class Server:
    """Local-only HTTP server for the flatmate expense app."""

    def __init__(self, host=_DEFAULT_HOST, port=_DEFAULT_PORT, database_path=None):
        self._host = host
        self._port = port
        self._database_path = database_path

    def run(self):
        database_path = self._database_path or os.environ.get("EXPENSE_DB") or str(_DEFAULT_DB_PATH)
        database = Database(database_path)
        expense_app = ExpenseApp(database)

        try:
            httpd = ThreadingHTTPServer((self._host, self._port), RequestHandler)
        except OSError as error:
            database.close()
            print("Could not start the server on %s:%s (%s)" % (self._host, self._port, error))
            return

        httpd.expense_app = expense_app
        httpd.daemon_threads = True

        print("Flatmate expense app running at http://%s:%d/" % (self._host, self._port))
        print("Database file: %s" % os.path.abspath(database_path))
        print("Press Ctrl+C to stop.")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopping server ...")
        finally:
            httpd.server_close()
            database.close()

    @staticmethod
    def main():
        port = int(os.environ.get("PORT", str(_DEFAULT_PORT)))
        Server(port=port).run()
