# Implements: REQ-4, REQ-6, REQ-7, REQ-9, REQ-13, REQ-14, REQ-19, REQ-20, REQ-22, CLS-Flatmate, CLS-Expense, CLS-Balance, CLS-Transfer
"""Plain data objects exchanged between the app layer and the HTTP layer."""


def _format_chf(rappen):
    """Format an integer amount of Rappen as a CHF string with exactly two decimals."""
    value = int(rappen)
    sign = "-" if value < 0 else ""
    value = abs(value)
    return "%s%d.%02d" % (sign, value // 100, value % 100)


class Flatmate:
    """A member of the flatmate roster."""

    def __init__(self, flatmate_id=None, name=""):
        self.id = flatmate_id
        self.name = name

    def to_dict(self):
        return {"id": self.id, "name": self.name}


class Expense:
    """A stored expense with the per-flatmate shares in Rappen."""

    def __init__(self, expense_id=None, payer_id=None, amount_rappen=0, description="", date="", shares=None):
        self.id = expense_id
        self.payer_id = payer_id
        self.amount_rappen = amount_rappen
        self.description = description
        self.date = date
        self.shares = dict(shares or {})

    def to_dict(self):
        sharers = sorted(self.shares.keys())
        return {
            "id": self.id,
            "payer_id": self.payer_id,
            "amount_rappen": self.amount_rappen,
            "amount_chf": _format_chf(self.amount_rappen),
            "description": self.description,
            "date": self.date,
            "sharers": sharers,
            "shares": {str(sharer_id): self.shares[sharer_id] for sharer_id in sharers},
        }


class Balance:
    """Net balance of one flatmate in Rappen (paid minus owed)."""

    def __init__(self, flatmate_id=None, name="", net_rappen=0):
        self.flatmate_id = flatmate_id
        self.name = name
        self.net_rappen = net_rappen

    def to_dict(self):
        return {
            "flatmate_id": self.flatmate_id,
            "name": self.name,
            "net_rappen": self.net_rappen,
            "net_chf": _format_chf(self.net_rappen),
        }


class Transfer:
    """One suggested settle-up payment from a debtor to a creditor."""

    def __init__(self, from_id=None, to_id=None, amount_rappen=0):
        self.from_id = from_id
        self.to_id = to_id
        self.amount_rappen = amount_rappen

    def to_dict(self):
        return {
            "from_id": self.from_id,
            "to_id": self.to_id,
            "amount_rappen": self.amount_rappen,
            "amount_chf": _format_chf(self.amount_rappen),
        }
