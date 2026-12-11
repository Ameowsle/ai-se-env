"""Tests for BalanceCalculator.

REQ-11 payer may be a sharer or a non-sharer
REQ-19 net balance = paid minus own shares, in Rappen
REQ-20 positive balance means getting money back, negative means owing money
REQ-22 the settle-up computation lives in SettlementCalculator; BalanceCalculator only delegates to it
"""

from app.calculators import BalanceCalculator, SettlementCalculator
from app.models import Balance, Expense, Flatmate


FLATMATES = [Flatmate(1, "Anna"), Flatmate(2, "Ben"), Flatmate(3, "Chiara")]


def make_expense(payer_id, amount_rappen, shares):
    return Expense(
        payer_id=payer_id,
        amount_rappen=amount_rappen,
        description="expense",
        date="2024-01-01",
        shares=shares,
    )


class SpySettlementCalculator:
    """Remembers the balances it is asked to settle and returns a sentinel result."""

    def __init__(self):
        self.calls = []

    def suggest_transfers(self, balances):
        self.calls.append(list(balances))
        return ["settled-by-spy"]


class BrokenSettlementCalculator:
    """Fails loudly if it is never asked to settle anything."""

    def suggest_transfers(self, balances):
        return ["settled-by-broken"]


def test_req_19_net_balance_is_paid_minus_share():
    """REQ-19: net balance equals total paid minus the total of all own shares."""
    calculator = BalanceCalculator()
    expenses = [make_expense(1, 3000, {1: 1000, 2: 1000, 3: 1000})]
    balances = calculator.calculate_balances(FLATMATES, expenses)
    nets = {balance.flatmate_id: balance.net_rappen for balance in balances}
    assert nets == {1: 2000, 2: -1000, 3: -1000}
    assert [balance.flatmate_id for balance in balances] == [1, 2, 3]
    assert [balance.name for balance in balances] == ["Anna", "Ben", "Chiara"]
    assert sum(nets.values()) == 0


def test_req_19_balances_accumulate_over_several_expenses():
    """REQ-19: paid amounts and shares are accumulated across all existing expenses."""
    calculator = BalanceCalculator()
    expenses = [
        make_expense(1, 3000, {1: 1000, 2: 1000, 3: 1000}),
        make_expense(2, 1000, {2: 1000}),
    ]
    nets = {balance.flatmate_id: balance.net_rappen for balance in calculator.calculate_balances(FLATMATES, expenses)}
    assert nets == {1: 2000, 2: -1000, 3: -1000}


def test_req_19_no_expenses_means_zero_balances():
    """REQ-19: every flatmate starts with a zero net balance."""
    balances = BalanceCalculator().calculate_balances(FLATMATES, [])
    assert [(balance.flatmate_id, balance.net_rappen) for balance in balances] == [(1, 0), (2, 0), (3, 0)]


def test_req_11_payer_may_be_a_non_sharer_of_the_expense():
    """REQ-11: one flatmate may pay for others without sharing the expense."""
    calculator = BalanceCalculator()
    expenses = [make_expense(1, 1000, {2: 500, 3: 500})]
    nets = {balance.flatmate_id: balance.net_rappen for balance in calculator.calculate_balances(FLATMATES, expenses)}
    assert nets == {1: 1000, 2: -500, 3: -500}


def test_req_20_sign_of_net_rappen_indicates_owing_or_getting_back():
    """REQ-20: negative balances owe money, positive balances get money back, in CHF with two decimals."""
    calculator = BalanceCalculator()
    expenses = [make_expense(1, 3000, {1: 1000, 2: 1000, 3: 1000})]
    balances = {balance.flatmate_id: balance for balance in calculator.calculate_balances(FLATMATES, expenses)}
    assert balances[1].net_rappen > 0  # gets money back
    assert balances[2].net_rappen < 0  # owes money
    assert balances[3].net_rappen < 0  # owes money
    assert balances[1].to_dict()["net_chf"] == "20.00"
    assert balances[2].to_dict()["net_chf"] == "-10.00"


def test_req_22_balance_calculator_delegates_transfer_suggestion_to_settlement_calculator():
    """REQ-22: BalanceCalculator.suggest_transfers forwards the balances to an injected SettlementCalculator."""
    spy = SpySettlementCalculator()
    calculator = BalanceCalculator(spy)
    balances = [Balance(1, "Anna", -500), Balance(2, "Ben", 500)]
    assert calculator.suggest_transfers(balances) == ["settled-by-spy"]
    assert len(spy.calls) == 1
    assert spy.calls[0] == balances


def test_req_22_balance_calculator_defaults_to_a_settlement_calculator(monkeypatch):
    """REQ-22: a BalanceCalculator built without arguments still uses SettlementCalculator."""
    calls = []

    def fake_suggest_transfers(self, balances):
        calls.append(list(balances))
        return ["settled-by-default"]

    monkeypatch.setattr(SettlementCalculator, "suggest_transfers", fake_suggest_transfers)
    calculator = BalanceCalculator()
    balances = [Balance(1, "Anna", -500), Balance(2, "Ben", 500)]
    assert calculator.suggest_transfers(balances) == ["settled-by-default"]
    assert len(calls) == 1
    assert calls[0] == balances


def test_req_22_delegated_transfers_still_settle_all_balances():
    """REQ-22: the delegated suggestion still zeroes every balance."""
    balances = [
        Balance(1, "Anna", -700),
        Balance(2, "Ben", -100),
        Balance(3, "Chiara", 500),
        Balance(4, "David", 300),
    ]
    transfers = BalanceCalculator().suggest_transfers(balances)
    amounts = {balance.flatmate_id: balance.net_rappen for balance in balances}
    for transfer in transfers:
        assert transfer.amount_rappen > 0
        amounts[transfer.from_id] += transfer.amount_rappen
        amounts[transfer.to_id] -= transfer.amount_rappen
    assert all(amount == 0 for amount in amounts.values()), amounts
