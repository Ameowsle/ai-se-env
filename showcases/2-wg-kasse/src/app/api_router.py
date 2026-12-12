# Implements: REQ-11, REQ-12, REQ-16, REQ-18, CLS-ApiRouter
"""Maps HTTP method plus path to a JSON response tuple."""

import re

from app.errors import ApiError

_EXPENSE_ID = re.compile(r"^/api/expenses/(\d+)$")
_SETTLEMENT_ID = re.compile(r"^/api/settlements/(\d+)$")


class ApiRouter:
    def __init__(self, members, expense_service, settlement_service, balance_service):
        self.members = members
        self.expense_service = expense_service
        self.settlement_service = settlement_service
        self.balance_service = balance_service

    def dispatch(self, method, path, body=None):
        normalised = self._normalise(path)
        try:
            if method == "GET":
                return self.route_get(normalised)
            if method == "POST":
                return self.route_post(normalised, body)
            if method == "DELETE":
                return self.route_delete(normalised)
            raise ApiError(405, f"method {method} is not allowed")
        except ApiError as error:
            return (error.status, {"error": error.message})

    def route_get(self, path):
        if path == "/api/members":
            return (200, self.members.list_members())
        if path == "/api/expenses":
            return (200, self.expense_service.list_expenses())
        if path == "/api/balances":
            return (200, self.balance_service.balances())
        if path == "/api/settle-up":
            return (200, self.balance_service.suggest_transfers())
        if path == "/api/settlements":
            return (200, self.settlement_service.list_settlements())
        raise ApiError(404, f"unknown route: {path}")

    def route_post(self, path, body):
        if path == "/api/expenses":
            return (201, self.expense_service.create_expense(body))
        if path == "/api/settlements":
            return (201, self.settlement_service.create_settlement(body))
        raise ApiError(404, f"unknown route: {path}")

    def route_delete(self, path):
        match = _EXPENSE_ID.match(path)
        if match:
            if self.expense_service.delete_expense(int(match.group(1))):
                return (204, None)
            raise ApiError(404, "expense not found")

        match = _SETTLEMENT_ID.match(path)
        if match:
            if self.settlement_service.delete_settlement(int(match.group(1))):
                return (204, None)
            raise ApiError(404, "settlement not found")

        raise ApiError(404, f"unknown route: {path}")

    def _normalise(self, path):
        if not path:
            return "/"
        cleaned = str(path).split("?", 1)[0].split("#", 1)[0]
        if len(cleaned) > 1 and cleaned.endswith("/"):
            cleaned = cleaned.rstrip("/") or "/"
        return cleaned
