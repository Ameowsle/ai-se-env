"""Tests for the data objects and CHF formatting.

REQ-4  a flatmate exposes an id and a name
REQ-9  amounts are integer Rappen displayed as CHF with two decimals
REQ-13 an expense payload carries id, payer, amount, description, date and sharers
REQ-20 balance payload expresses the net balance in Rappen and in CHF with two decimals
REQ-22 a transfer payload carries from, to and the amount in CHF
REQ-32 no currency, category, receipt or recurrence fields
"""

import pytest

from app.models import Balance, Expense, Flatmate, Transfer


def test_req_4_flatmate_to_dict_exposes_id_and_name():
    """REQ-4: each flatmate has an id and a name."""
    assert Flatmate(3, "Chiara").to_dict() == {"id": 3, "name": "Chiara"}


@pytest.mark.parametrize(
    "rappen,expected",
    [
        (0, "0.00"),
        (5, "0.05"),
        (99, "0.99"),
        (100, "1.00"),
        (12345, "123.45"),
        (-1, "-0.01"),
        (-1250, "-12.50"),
        (-100000, "-1000.00"),
    ],
)
def test_req_9_amounts_are_formatted_as_chf_with_two_decimals(rappen, expected):
    """REQ-9: an integer Rappen amount is displayed as CHF with exactly two decimals."""
    expense = Expense(
        expense_id=1,
        payer_id=1,
        amount_rappen=rappen,
        description="expense",
        date="2024-01-01",
        shares={},
    )
    assert expense.to_dict()["amount_chf"] == expected


def test_req_13_expense_to_dict_includes_id_and_all_required_fields():
    """REQ-13: an expense payload contains its id, payer, amount, description, date and the sharers."""
    expense = Expense(
        expense_id=7,
        payer_id=2,
        amount_rappen=1000,
        description="Pizza",
        date="2024-05-01",
        shares={3: 500, 1: 500},
    )
    payload = expense.to_dict()
    assert payload["id"] == 7
    assert payload["payer_id"] == 2
    assert payload["amount_rappen"] == 1000
    assert payload["amount_chf"] == "10.00"
    assert payload["description"] == "Pizza"
    assert payload["date"] == "2024-05-01"
    assert payload["sharers"] == [1, 3]
    assert payload["shares"] == {"1": 500, "3": 500}


def test_req_20_balance_payload_reports_rappen_and_chf():
    """REQ-20: a balance is reported in Rappen and in CHF with two decimals, sign carries owing/getting back."""
    negative = Balance(1, "Anna", -1250).to_dict()
    assert negative["flatmate_id"] == 1
    assert negative["name"] == "Anna"
    assert negative["net_rappen"] == -1250
    assert negative["net_chf"] == "-12.50"

    positive = Balance(2, "Ben", 805).to_dict()
    assert positive["net_rappen"] == 805
    assert positive["net_chf"] == "8.05"


def test_req_22_transfer_payload_reports_from_to_and_amount():
    """REQ-22: a suggested transfer names the from-flatmate, the to-flatmate and the amount in CHF."""
    payload = Transfer(1, 2, 1050).to_dict()
    assert payload["from_id"] == 1
    assert payload["to_id"] == 2
    assert payload["amount_rappen"] == 1050
    assert payload["amount_chf"] == "10.50"


def test_req_32_expense_payload_has_no_currency_or_category_fields():
    """REQ-32: only CHF exists, so no currency selection, categories, receipts or recurrence are exposed."""
    payload = Expense(
        expense_id=1,
        payer_id=1,
        amount_rappen=100,
        description="expense",
        date="2024-01-01",
        shares={1: 100},
    ).to_dict()
    for key in ("currency", "category", "categories", "receipt", "receipts", "recurring"):
        assert key not in payload, key
