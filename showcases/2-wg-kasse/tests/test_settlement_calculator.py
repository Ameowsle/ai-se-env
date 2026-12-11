"""Tests for SettlementCalculator, the dedicated settle-up algorithm.

REQ-22 the suggested transfers bring every flatmate's net balance to zero
REQ-23 largest debt is matched with the largest credit, at most n-1 transfers
REQ-24 sum of transfers equals the sum of all positive balances, no zero balance appears
"""

import pytest

from app.calculators import SettlementCalculator
from app.models import Balance, Transfer


BALANCE_SETS = [
    {1: -1000, 2: 1000},
    {1: -1000, 2: 1000, 3: 0},
    {1: -700, 2: -100, 3: 500, 4: 300},
    {1: -300, 2: -200, 3: -100, 4: 250, 5: 350},
    {1: -333, 2: -333, 3: -334, 4: 500, 5: 500},
    {1: -1250, 2: -750, 3: 2000, 4: 0},
    {1: -1, 2: -1, 3: -1, 4: 3},
    {1: -5000, 2: -5000, 3: -5000, 4: 5000, 5: 5000, 6: 5000},
]


def as_balances(net_values):
    return [Balance(flatmate_id, "F%d" % flatmate_id, net) for flatmate_id, net in net_values.items()]


def apply_transfers(balances, transfers):
    """Apply the suggested transfers and return the resulting net amounts."""
    amounts = {balance.flatmate_id: balance.net_rappen for balance in balances}
    for transfer in transfers:
        assert isinstance(transfer, Transfer)
        assert transfer.amount_rappen > 0
        assert transfer.from_id != transfer.to_id
        assert transfer.from_id in amounts and transfer.to_id in amounts
        amounts[transfer.from_id] += transfer.amount_rappen
        amounts[transfer.to_id] -= transfer.amount_rappen
    return amounts


@pytest.mark.parametrize("net_values", BALANCE_SETS)
def test_req_22_transfers_bring_every_balance_to_zero(net_values):
    """REQ-22: if all suggested transfers are executed every net balance becomes zero."""
    balances = as_balances(net_values)
    transfers = SettlementCalculator().suggest_transfers(balances)
    amounts = apply_transfers(balances, transfers)
    assert all(amount == 0 for amount in amounts.values()), amounts


def test_req_22_suggest_transfers_does_not_mutate_the_given_balances():
    """REQ-22: computing the suggestions leaves the input balances untouched."""
    balances = as_balances({1: -700, 2: -100, 3: 800})
    before = [(balance.flatmate_id, balance.net_rappen) for balance in balances]
    SettlementCalculator().suggest_transfers(balances)
    assert [(balance.flatmate_id, balance.net_rappen) for balance in balances] == before


@pytest.mark.parametrize("net_values", BALANCE_SETS)
def test_req_23_at_most_nonzero_minus_one_transfers(net_values):
    """REQ-23: no more than (number of flatmates with a non-zero balance minus one) transfers."""
    balances = as_balances(net_values)
    transfers = SettlementCalculator().suggest_transfers(balances)
    nonzero = sum(1 for balance in balances if balance.net_rappen != 0)
    assert len(transfers) <= max(nonzero - 1, 0)


def test_req_23_largest_debt_is_matched_with_largest_credit():
    """REQ-23: the first suggested transfer matches the largest debt with the largest credit."""
    balances = [
        Balance(1, "Anna", -700),
        Balance(2, "Ben", -100),
        Balance(3, "Chiara", 500),
        Balance(4, "David", 300),
    ]
    transfers = SettlementCalculator().suggest_transfers(balances)
    assert transfers, "expected settle-up suggestions"
    first = transfers[0]
    assert first.from_id == 1  # largest debt
    assert first.to_id == 3  # largest credit
    assert first.amount_rappen == 500


def test_req_23_transfer_amount_is_the_smaller_of_the_two_balances():
    """REQ-23: when the credit is smaller than the debt only the credit is transferred."""
    balances = [
        Balance(1, "Anna", -500),
        Balance(2, "Ben", -200),
        Balance(3, "Chiara", 300),
        Balance(4, "David", 400),
    ]
    transfers = SettlementCalculator().suggest_transfers(balances)
    assert transfers[0].from_id == 1
    assert transfers[0].to_id == 4
    assert transfers[0].amount_rappen == 400
    assert all(transfer.amount_rappen > 0 for transfer in transfers)


def test_req_23_single_debtor_pays_every_creditor():
    """REQ-23: a single debtor is matched against the remaining creditors in turn."""
    balances = [Balance(1, "Anna", -1000), Balance(2, "Ben", 400), Balance(3, "Chiara", 600)]
    transfers = SettlementCalculator().suggest_transfers(balances)
    assert len(transfers) == 2
    assert all(transfer.from_id == 1 for transfer in transfers)
    assert {transfer.to_id for transfer in transfers} == {2, 3}
    assert sum(transfer.amount_rappen for transfer in transfers) == 1000


def test_req_23_two_debtors_and_one_creditor_need_two_transfers():
    """REQ-23: the fewest possible number of transfers is produced, not one per Rappen split."""
    balances = [Balance(1, "Anna", -500), Balance(2, "Ben", -500), Balance(3, "Chiara", 1000)]
    transfers = SettlementCalculator().suggest_transfers(balances)
    assert len(transfers) == 2
    assert all(transfer.to_id == 3 for transfer in transfers)
    assert sorted(transfer.amount_rappen for transfer in transfers) == [500, 500]


@pytest.mark.parametrize("net_values", BALANCE_SETS)
def test_req_24_transfer_sum_equals_sum_of_positive_balances(net_values):
    """REQ-24: the sum of all transfer amounts equals the sum of all positive net balances."""
    balances = as_balances(net_values)
    transfers = SettlementCalculator().suggest_transfers(balances)
    positive_sum = sum(balance.net_rappen for balance in balances if balance.net_rappen > 0)
    assert sum(transfer.amount_rappen for transfer in transfers) == positive_sum


@pytest.mark.parametrize("net_values", BALANCE_SETS)
def test_req_24_zero_balance_flatmates_never_appear(net_values):
    """REQ-24: a flatmate with a zero balance appears in no suggested transfer."""
    balances = as_balances(net_values)
    transfers = SettlementCalculator().suggest_transfers(balances)
    zero_ids = {flatmate_id for flatmate_id, net in net_values.items() if net == 0}
    involved = set()
    for transfer in transfers:
        involved.add(transfer.from_id)
        involved.add(transfer.to_id)
    assert involved.isdisjoint(zero_ids), involved & zero_ids


def test_req_24_zero_balance_flatmate_case_with_known_suggestion():
    """REQ-24: only the debtor and the creditor appear, the two zero balances stay out."""
    balances = [
        Balance(1, "Anna", -500),
        Balance(2, "Ben", 0),
        Balance(3, "Chiara", 500),
        Balance(4, "David", 0),
    ]
    transfers = SettlementCalculator().suggest_transfers(balances)
    assert [(transfer.from_id, transfer.to_id, transfer.amount_rappen) for transfer in transfers] == [(1, 3, 500)]


def test_req_24_all_balances_zero_means_no_transfers():
    """REQ-24: when everyone is settled no transfers are suggested."""
    balances = [Balance(1, "Anna", 0), Balance(2, "Ben", 0), Balance(3, "Chiara", 0)]
    assert SettlementCalculator().suggest_transfers(balances) == []


def test_req_24_no_balances_at_all_means_no_transfers():
    """REQ-24: an empty balance list produces an empty settle-up suggestion."""
    assert SettlementCalculator().suggest_transfers([]) == []
