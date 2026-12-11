# Implements: REQ-8, REQ-9, REQ-10, REQ-11, REQ-19, REQ-20, REQ-21, REQ-22, REQ-23, REQ-24, CLS-SplitCalculator, CLS-BalanceCalculator, CLS-SettlementCalculator
"""Pure computation helpers: splitting expenses and deriving balances/transfers."""

try:  # pragma: no cover - import style depends on how the app is started
    from .models import Balance, Transfer
except ImportError:  # pragma: no cover
    from models import Balance, Transfer


class SplitCalculator:
    """Splits an amount in Rappen equally, distributing the remainder to the earliest sharers."""

    def order_sharers(self, sharer_ids):
        """Return the sharer ids sorted ascending: the flattened sharer ordering."""
        return sorted({int(sharer_id) for sharer_id in sharer_ids})

    def split(self, amount_rappen, ordered_sharer_ids):
        """Return a dict mapping sharer id to share in Rappen; shares always sum to the amount."""
        ordered = list(ordered_sharer_ids)
        if not ordered:
            raise ValueError("at least one sharer is required")
        total = int(amount_rappen)
        count = len(ordered)
        base_share = total // count
        remainder = total % count
        shares = {}
        for index, sharer_id in enumerate(ordered):
            # the first `remainder` sharers in the flattened ordering get one extra Rappen
            share = base_share + (1 if index < remainder else 0)
            shares[sharer_id] = share
        return shares


class SettlementCalculator:
    """Suggests the minimal list of settle-up transfers that zeroes every net balance."""

    def suggest_transfers(self, balances):
        """Match the largest debt against the largest credit until every balance is zero."""
        amounts = {balance.flatmate_id: balance.net_rappen for balance in balances}
        transfers = []
        while True:
            debtors = [flatmate_id for flatmate_id, amount in amounts.items() if amount < 0]
            creditors = [flatmate_id for flatmate_id, amount in amounts.items() if amount > 0]
            if not debtors or not creditors:
                break
            debtor = min(debtors, key=lambda flatmate_id: (amounts[flatmate_id], flatmate_id))
            creditor = max(creditors, key=lambda flatmate_id: (amounts[flatmate_id], -flatmate_id))
            amount = min(-amounts[debtor], amounts[creditor])
            transfers.append(Transfer(debtor, creditor, amount))
            amounts[debtor] += amount
            amounts[creditor] -= amount
        return transfers


class BalanceCalculator:
    """Computes net balances per flatmate and delegates the transfer suggestion."""

    def __init__(self, settlement_calculator=None):
        self._settlement_calculator = (
            settlement_calculator if settlement_calculator is not None else SettlementCalculator()
        )

    def calculate_balances(self, flatmates, expenses):
        paid = {flatmate.id: 0 for flatmate in flatmates}
        owed = {flatmate.id: 0 for flatmate in flatmates}
        for expense in expenses:
            if expense.payer_id in paid:
                paid[expense.payer_id] += expense.amount_rappen
            for sharer_id, share in expense.shares.items():
                if sharer_id in owed:
                    owed[sharer_id] += share
        return [
            Balance(flatmate.id, flatmate.name, paid[flatmate.id] - owed[flatmate.id])
            for flatmate in flatmates
        ]

    def suggest_transfers(self, balances):
        """Thin delegation kept for existing callers; the computation lives in SettlementCalculator."""
        return self._settlement_calculator.suggest_transfers(balances)
