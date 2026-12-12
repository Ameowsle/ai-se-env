# Implements: REQ-8, REQ-9, REQ-10, REQ-13, REQ-17, REQ-18, REQ-19, CLS-BalanceService, CLS-ExpenseService, CLS-SettlementService
"""Application services: balances, expenses and settlements."""

import re
from datetime import date

from app.errors import ApiError

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _pick(payload, *keys):
    for key in keys:
        if key in payload and payload[key] is not None:
            return payload[key]
    return None


def _member_id(value, field):
    if isinstance(value, bool) or value is None:
        raise ApiError(400, f"{field} must be a member id")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    raise ApiError(400, f"{field} must be a member id")


def _amount_rappen(payload, money):
    if payload.get("amount") is not None:
        if not money.valid_amount(payload["amount"]):
            raise ApiError(400, "amount must be positive with at most 2 decimals")
        return money.to_rappen(payload["amount"])
    value = payload.get("amount_rappen")
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ApiError(400, "amount must be positive with at most 2 decimals")
    return value


def _normalise_date(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return date.today().isoformat()
    if not isinstance(value, str):
        raise ApiError(400, "date must be an ISO date (YYYY-MM-DD)")
    text = value.strip()
    if not _ISO_DATE.match(text):
        raise ApiError(400, "date must be an ISO date (YYYY-MM-DD)")
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise ApiError(400, "date must be a valid ISO date (YYYY-MM-DD)")


class BalanceService:
    def __init__(self, members, expenses, settlements, calculator):
        self.members = members
        self.expenses = expenses
        self.settlements = settlements
        self.calculator = calculator

    def balances(self):
        members = self.members.list_members()
        totals = {member["id"]: 0 for member in members}

        for expense in self.expenses.list_expenses():
            payer_id = expense["payer_id"]
            totals[payer_id] = totals.get(payer_id, 0) + expense["amount_rappen"]
            for participant in expense["participants"]:
                member_id = participant["id"]
                totals[member_id] = totals.get(member_id, 0) - participant["share_rappen"]

        for settlement in self.settlements.list_settlements():
            payer_id = settlement["from_id"]
            recipient_id = settlement["to_id"]
            totals[payer_id] = totals.get(payer_id, 0) + settlement["amount_rappen"]
            totals[recipient_id] = totals.get(recipient_id, 0) - settlement["amount_rappen"]

        return [
            {
                "id": member["id"],
                "name": member["name"],
                "balance_rappen": totals.get(member["id"], 0),
                "balance": round(totals.get(member["id"], 0) / 100, 2),
            }
            for member in members
        ]

    def suggest_transfers(self):
        return self.calculator.suggest_transfers(self.balances())


class ExpenseService:
    def __init__(self, expenses, members, money):
        self.expenses = expenses
        self.members = members
        self.money = money

    def validate(self, payload):
        if not isinstance(payload, dict):
            raise ApiError(400, "request body must be a JSON object")

        payer_id = _member_id(_pick(payload, "payer", "payer_id"), "payer")
        amount_rappen = _amount_rappen(payload, self.money)

        description = payload.get("description")
        if not isinstance(description, str) or not description.strip():
            raise ApiError(400, "description must be non-empty text")

        expense_date = _normalise_date(payload.get("date"))

        raw_participants = payload.get("participants")
        if not isinstance(raw_participants, list) or not raw_participants:
            raise ApiError(400, "participants must be a non-empty list of member ids")
        participant_ids = []
        for raw in raw_participants:
            member_id = _member_id(raw, "participants")
            if member_id not in participant_ids:
                participant_ids.append(member_id)

        if payer_id not in participant_ids:
            raise ApiError(400, "payer must be included in the participants")

        return {
            "payer_id": payer_id,
            "amount_rappen": amount_rappen,
            "description": description.strip(),
            "date": expense_date,
            "participant_ids": participant_ids,
        }

    def create_expense(self, payload):
        data = self.validate(payload)

        if self.members.get_member(data["payer_id"]) is None:
            raise ApiError(400, f"unknown member id: {data['payer_id']}")

        participants = []
        for member_id in data["participant_ids"]:
            member = self.members.get_member(member_id)
            if member is None:
                raise ApiError(400, f"unknown member id: {member_id}")
            participants.append(member)

        shares = self.money.split(data["amount_rappen"], participants)
        return self.expenses.insert_expense(
            data["payer_id"],
            data["amount_rappen"],
            data["description"],
            data["date"],
            shares,
        )

    def list_expenses(self):
        return self.expenses.list_expenses()

    def delete_expense(self, expense_id):
        return self.expenses.delete_expense(expense_id)


class SettlementService:
    def __init__(self, settlements, members, money):
        self.settlements = settlements
        self.members = members
        self.money = money

    def create_settlement(self, payload):
        if not isinstance(payload, dict):
            raise ApiError(400, "request body must be a JSON object")

        from_id = _member_id(_pick(payload, "from", "from_id"), "from")
        to_id = _member_id(_pick(payload, "to", "to_id"), "to")
        amount_rappen = _amount_rappen(payload, self.money)
        settlement_date = _normalise_date(payload.get("date"))

        if self.members.get_member(from_id) is None:
            raise ApiError(400, f"unknown member id: {from_id}")
        if self.members.get_member(to_id) is None:
            raise ApiError(400, f"unknown member id: {to_id}")
        if from_id == to_id:
            raise ApiError(400, "a member cannot settle a payment with themselves")

        return self.settlements.insert_settlement(from_id, to_id, amount_rappen, settlement_date)

    def list_settlements(self):
        return self.settlements.list_settlements()

    def delete_settlement(self, settlement_id):
        return self.settlements.delete_settlement(settlement_id)
