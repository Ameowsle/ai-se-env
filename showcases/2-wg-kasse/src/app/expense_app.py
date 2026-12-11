# Implements: REQ-5, REQ-7, REQ-8, REQ-9, REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-16, REQ-18, REQ-19, REQ-20, REQ-21, REQ-22, REQ-23, REQ-24, REQ-26, REQ-29, REQ-31, REQ-32, CLS-ExpenseApp
"""Application layer: validates requests, coordinates calculators and persistence."""

import datetime
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

try:  # pragma: no cover - import style depends on how the app is started
    from .calculators import BalanceCalculator, SettlementCalculator, SplitCalculator
    from .database import Database
    from .errors import NotFoundError, ValidationError
    from .models import Expense
except ImportError:  # pragma: no cover
    from calculators import BalanceCalculator, SettlementCalculator, SplitCalculator
    from database import Database
    from errors import NotFoundError, ValidationError
    from models import Expense


_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_INTEGER_PATTERN = re.compile(r"^-?\d+$")


class ExpenseApp:
    """Use-case level API of the flatmate expense app."""

    def __init__(self, database=None):
        self._database = database if database is not None else Database()
        self._split_calculator = SplitCalculator()
        self._settlement_calculator = SettlementCalculator()
        self._balance_calculator = BalanceCalculator(self._settlement_calculator)

    # --- read operations -------------------------------------------------

    def get_flatmates(self):
        return self._database.list_flatmates()

    def list_expenses(self):
        return self._database.list_expenses()

    def get_balances(self):
        flatmates = self._database.list_flatmates()
        expenses = self._database.list_expenses()
        return self._balance_calculator.calculate_balances(flatmates, expenses)

    def get_settle_up(self):
        flatmates = self._database.list_flatmates()
        expenses = self._database.list_expenses()
        balances = self._balance_calculator.calculate_balances(flatmates, expenses)
        return self._settlement_calculator.suggest_transfers(balances)

    # --- write operations ------------------------------------------------

    def create_expense(self, request):
        if not isinstance(request, dict):
            raise ValidationError("Request body must be a JSON object")

        flatmates = self._database.list_flatmates()
        payer_id = self._validate_payer(request, flatmates)
        amount_rappen = self._validate_amount(request)
        description = self._validate_description(request)
        date = self._validate_date(request)
        sharer_ids = self._validate_sharers(request, flatmates)

        ordered_sharer_ids = self._split_calculator.order_sharers(sharer_ids)
        shares = self._split_calculator.split(amount_rappen, ordered_sharer_ids)

        expense = Expense(
            payer_id=payer_id,
            amount_rappen=amount_rappen,
            description=description,
            date=date,
            shares=shares,
        )
        expense.id = self._database.insert_expense(expense)
        return expense

    def delete_expense(self, expense_id):
        deleted = self._database.delete_expense(expense_id)
        if deleted == 0:
            raise NotFoundError("Expense %s does not exist" % (expense_id,))
        return None

    # --- validation helpers ---------------------------------------------

    def _validate_payer(self, request, flatmates):
        valid_ids = {flatmate.id for flatmate in flatmates}
        raw = request.get("payer_id")
        if raw is None:
            raw = request.get("payer")
        if raw is None or isinstance(raw, bool):
            raise ValidationError("A payer (payer_id) is required")
        if isinstance(raw, int):
            if raw not in valid_ids:
                raise ValidationError("payer_id does not match an existing flatmate")
            return raw
        if isinstance(raw, str):
            text = raw.strip()
            for flatmate in flatmates:
                if flatmate.name.lower() == text.lower():
                    return flatmate.id
            if _INTEGER_PATTERN.match(text) and int(text) in valid_ids:
                return int(text)
        raise ValidationError("payer_id must be the id of an existing flatmate")

    def _validate_amount(self, request):
        if "amount_rappen" in request:
            amount_rappen = self._as_rappen(request["amount_rappen"])
        elif "amount" in request:
            amount_rappen = self._chf_to_rappen(request["amount"])
        else:
            raise ValidationError("amount_rappen (integer Rappen) is required")
        if amount_rappen <= 0:
            raise ValidationError("amount must be greater than zero")
        return amount_rappen

    def _as_rappen(self, value):
        if isinstance(value, bool):
            raise ValidationError("amount_rappen must be an integer number of Rappen")
        if isinstance(value, int):
            return value
        if isinstance(value, float) and value.is_integer():
            return int(value)
        if isinstance(value, str) and _INTEGER_PATTERN.match(value.strip()):
            return int(value.strip())
        raise ValidationError("amount_rappen must be an integer number of Rappen")

    def _chf_to_rappen(self, value):
        if isinstance(value, bool) or value is None:
            raise ValidationError("amount must be a number")
        if isinstance(value, int):
            return value * 100
        text = str(value).strip()
        try:
            decimal_value = Decimal(text)
        except (InvalidOperation, ValueError):
            raise ValidationError("amount must be a number")
        if not decimal_value.is_finite():
            raise ValidationError("amount must be a number")
        rappen = decimal_value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) * 100
        return int(rappen)

    def _validate_description(self, request):
        raw = request.get("description")
        if not isinstance(raw, str) or not raw.strip():
            raise ValidationError("description must be a non-empty string")
        return raw.strip()

    def _validate_date(self, request):
        raw = request.get("date")
        if not isinstance(raw, str):
            raise ValidationError("date must be a string in YYYY-MM-DD format")
        text = raw.strip()
        if not _DATE_PATTERN.match(text):
            raise ValidationError("date must be in YYYY-MM-DD format")
        try:
            datetime.date.fromisoformat(text)
        except ValueError:
            raise ValidationError("date is not a valid calendar date")
        return text

    def _validate_sharers(self, request, flatmates):
        raw = request.get("sharers")
        if raw is None:
            raw = request.get("sharer_ids")
        if not isinstance(raw, list) or not raw:
            raise ValidationError("sharers must be a non-empty list of flatmate ids")
        valid_ids = {flatmate.id for flatmate in flatmates}
        sharer_ids = []
        for entry in raw:
            flatmate_id = self._as_flatmate_id(entry)
            if flatmate_id not in valid_ids:
                raise ValidationError("sharer %s does not match an existing flatmate" % (flatmate_id,))
            if flatmate_id not in sharer_ids:
                sharer_ids.append(flatmate_id)
        return sharer_ids

    def _as_flatmate_id(self, value):
        if isinstance(value, bool):
            raise ValidationError("every sharer must be a flatmate id")
        if isinstance(value, int):
            return value
        if isinstance(value, str) and _INTEGER_PATTERN.match(value.strip()):
            return int(value.strip())
        raise ValidationError("every sharer must be a flatmate id")
