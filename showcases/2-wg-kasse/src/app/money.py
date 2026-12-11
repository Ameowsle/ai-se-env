# Implements: REQ-10, REQ-19, REQ-25, CLS-Money
"""Amount handling: CHF parsing and equal splitting in integer Rappen."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from app.errors import ApiError


def _as_decimal(value):
    if isinstance(value, bool) or value is None:
        raise ValueError("not a number")
    text = repr(value) if isinstance(value, float) else str(value).strip()
    return Decimal(text)


class Money:
    """Converts CHF amounts to Rappen, validates them and splits them fairly."""

    def to_rappen(self, value):
        try:
            amount = _as_decimal(value)
        except (InvalidOperation, ValueError):
            raise ApiError(400, "amount must be a number")
        if not amount.is_finite():
            raise ApiError(400, "amount must be a number")
        rappen = (amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        return int(rappen)

    def valid_amount(self, value):
        try:
            amount = _as_decimal(value)
        except (InvalidOperation, ValueError):
            return False
        if not amount.is_finite() or amount <= 0:
            return False
        exponent = amount.as_tuple().exponent
        if not isinstance(exponent, int):
            return False
        return exponent >= -2

    def split(self, amount_rappen, participants):
        participants = list(participants)
        if not participants:
            return {}
        ordered = sorted(participants, key=lambda member: (str(member["name"]).casefold(), member["id"]))
        base = amount_rappen // len(ordered)
        remainder = amount_rappen - base * len(ordered)
        shares = {}
        for position, member in enumerate(ordered):
            shares[member["id"]] = base + (1 if position < remainder else 0)
        return shares
