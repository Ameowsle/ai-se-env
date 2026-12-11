"""HTTP level tests for the JSON API (server started in-process on 127.0.0.1).

REQ-3  no login, password, session or cookie
REQ-4  flatmates endpoint returns id and name
REQ-5  no endpoint to add or remove flatmates
REQ-12 invalid expense requests return HTTP 400 with a JSON error and are not persisted
REQ-13 creating an expense returns 201 with the created expense including its id
REQ-14 the expenses endpoint returns all stored expenses
REQ-16 an existing expense can be deleted via the API
REQ-18 deleting an unknown expense id returns HTTP 404 with a JSON error
REQ-26 all endpoints answer with application/json, unexpected errors give HTTP 500 JSON
REQ-28 the server binds to 127.0.0.1 only
"""

import inspect
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from app.database import Database
from app.expense_app import ExpenseApp
from app.request_handler import RequestHandler
from app.server import Server


@pytest.fixture()
def api(tmp_path):
    database = Database(tmp_path / "expenses.db")
    application = ExpenseApp(database)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), RequestHandler)
    httpd.expense_app = application
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base_url = "http://127.0.0.1:%d" % httpd.server_address[1]
    try:
        yield base_url, application, httpd
    finally:
        httpd.shutdown()
        httpd.server_close()
        database.close()
        thread.join(timeout=5)


def call(base_url, path, method="GET", payload=None):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(base_url + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def expense_payload(**overrides):
    payload = {
        "payer_id": 1,
        "amount_rappen": 3000,
        "description": "Groceries",
        "date": "2024-05-01",
        "sharers": [1, 2, 3],
    }
    payload.update(overrides)
    return payload


def test_req_4_flatmates_endpoint_returns_id_and_name(api):
    """REQ-4: the read-only flatmates endpoint returns each flatmate's id and name."""
    base_url, _, _ = api
    status, headers, body = call(base_url, "/api/flatmates")
    assert status == 200
    assert headers.get("Content-Type", "").startswith("application/json")
    flatmates = json.loads(body)
    assert 4 <= len(flatmates) <= 6
    for flatmate in flatmates:
        assert set(flatmate) == {"id", "name"}


def test_req_3_no_authentication_is_required(api):
    """REQ-3: requests work without login, session or cookie, and no cookie is set."""
    base_url, _, _ = api
    status, headers, body = call(base_url, "/api/expenses")
    assert status == 200
    assert headers.get("Set-Cookie") is None
    assert json.loads(body) == []


def test_req_13_create_expense_returns_201_with_id(api):
    """REQ-13: a valid expense request returns HTTP 201 and the created expense including its id."""
    base_url, _, _ = api
    status, headers, body = call(base_url, "/api/expenses", method="POST", payload=expense_payload())
    assert status == 201
    assert headers.get("Content-Type", "").startswith("application/json")
    created = json.loads(body)
    assert created["id"] is not None
    assert created["description"] == "Groceries"
    assert created["amount_rappen"] == 3000
    assert created["sharers"] == [1, 2, 3]


def test_req_14_expenses_endpoint_lists_stored_expenses(api):
    """REQ-14: the expenses endpoint returns all stored expenses with their sharer list."""
    base_url, application, _ = api
    application.create_expense(expense_payload())
    status, headers, body = call(base_url, "/api/expenses")
    assert status == 200
    assert headers.get("Content-Type", "").startswith("application/json")
    expenses = json.loads(body)
    assert len(expenses) == 1
    assert expenses[0]["description"] == "Groceries"
    assert expenses[0]["sharers"] == [1, 2, 3]


@pytest.mark.parametrize(
    "payload",
    [
        expense_payload(payer_id=999),
        expense_payload(payer_id=None),
        expense_payload(amount_rappen=0),
        expense_payload(amount_rappen=-100),
        expense_payload(description=""),
        expense_payload(date="05/01/2024"),
        expense_payload(date="2024-02-30"),
        expense_payload(sharers=[]),
        expense_payload(sharers=[1, 99]),
    ],
)
def test_req_12_invalid_expense_returns_400_json_and_is_not_stored(api, payload):
    """REQ-12: an invalid expense request returns HTTP 400 with a JSON error and persists nothing."""
    base_url, application, _ = api
    status, headers, body = call(base_url, "/api/expenses", method="POST", payload=payload)
    assert status == 400
    assert headers.get("Content-Type", "").startswith("application/json")
    assert "error" in json.loads(body)
    assert application.list_expenses() == []


def test_req_16_delete_existing_expense_returns_204_and_removes_it(api):
    """REQ-16: deleting a stored expense by id removes it."""
    base_url, application, _ = api
    created = application.create_expense(expense_payload())
    status, _, _ = call(base_url, "/api/expenses/%d" % created.id, method="DELETE")
    assert status == 204
    assert application.list_expenses() == []
    status, _, body = call(base_url, "/api/expenses")
    assert status == 200
    assert json.loads(body) == []


def test_req_18_delete_unknown_expense_returns_404_json(api):
    """REQ-18: deleting an expense id that does not exist returns HTTP 404 with a JSON error."""
    base_url, _, _ = api
    status, headers, body = call(base_url, "/api/expenses/999", method="DELETE")
    assert status == 404
    assert headers.get("Content-Type", "").startswith("application/json")
    assert "error" in json.loads(body)


def test_req_5_no_endpoint_to_add_or_remove_flatmates(api):
    """REQ-5: there is no API for adding, renaming or removing flatmates."""
    base_url, _, _ = api
    for path, method in (("/api/flatmates", "POST"), ("/api/flatmates/1", "DELETE")):
        status, headers, body = call(base_url, path, method=method)
        assert status == 404, (path, method, status)
        assert headers.get("Content-Type", "").startswith("application/json")
        assert "error" in json.loads(body)


def test_req_26_all_get_endpoints_answer_with_json(api):
    """REQ-26: every endpoint returns the application/json content type."""
    base_url, application, _ = api
    application.create_expense(expense_payload())
    for path in ("/api/flatmates", "/api/expenses", "/api/balances", "/api/settle-up"):
        status, headers, body = call(base_url, path)
        assert status == 200, path
        assert headers.get("Content-Type", "").startswith("application/json"), path
        json.loads(body)


def test_req_26_unknown_endpoint_returns_404_json(api):
    """REQ-26: an unknown API path answers with a JSON error instead of dropping the connection."""
    base_url, _, _ = api
    status, headers, body = call(base_url, "/api/unknown")
    assert status == 404
    assert headers.get("Content-Type", "").startswith("application/json")
    assert "error" in json.loads(body)


def test_req_26_unexpected_server_error_returns_500_json(api, monkeypatch):
    """REQ-26: an unexpected server error returns HTTP 500 with a JSON error message."""
    base_url, application, _ = api

    def boom():
        raise RuntimeError("boom")

    monkeypatch.setattr(application, "get_balances", boom)
    status, headers, body = call(base_url, "/api/balances")
    assert status == 500
    assert headers.get("Content-Type", "").startswith("application/json")
    assert "error" in json.loads(body)


def test_req_28_server_binds_to_localhost_only(api):
    """REQ-28: the server binds to 127.0.0.1, not to all network interfaces."""
    _, _, httpd = api
    assert httpd.server_address[0] == "127.0.0.1"
    default_host = inspect.signature(Server.__init__).parameters["host"].default
    assert default_host == "127.0.0.1"
