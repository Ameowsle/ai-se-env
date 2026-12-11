"""Tests for the application layer (ExpenseApp).

REQ-5  no API to add, rename or remove flatmates; no edit API for expenses
REQ-7  create an expense with payer, amount, description, date and sharers
REQ-8  equal split among the selected sharers
REQ-9  amounts are integer Rappen
REQ-10 remainder distribution, exact sum
REQ-11 payer may be a sharer or a non-sharer
REQ-12 invalid requests are rejected and not persisted
REQ-13 created expense is persisted and returned with an id
REQ-14 stored expenses expose id, payer, amount, description, date and sharers
REQ-15 expenses are listed most recent first
REQ-16 delete by id, no other modification
REQ-18 deleting an unknown id is a not-found error
REQ-21 deleted expenses no longer influence balances or settle-up suggestions
REQ-22 the settle-up suggestion is computed by SettlementCalculator and zeroes every balance
REQ-23 the settle-up suggestion is minimal
REQ-24 transfer sum equals the positive balances, zero balances stay out
REQ-29 concurrent writes are all stored, balances stay consistent
REQ-32 one currency (CHF), no currency selection, categories, receipts or recurrence
"""

import threading

import pytest

from app.calculators import SettlementCalculator
from app.database import Database
from app.errors import NotFoundError, ValidationError
from app.expense_app import ExpenseApp
from app.models import Transfer


@pytest.fixture()
def app_env(tmp_path):
    database = Database(tmp_path / "expenses.db")
    application = ExpenseApp(database)
    try:
        yield application, database
    finally:
        database.close()


def valid_request(**overrides):
    request = {
        "payer_id": 1,
        "amount_rappen": 3000,
        "description": "Groceries",
        "date": "2024-05-01",
        "sharers": [1, 2, 3],
    }
    request.update(overrides)
    return request


def test_req_7_create_expense_stores_payer_amount_description_date_and_sharers(app_env):
    """REQ-7: a valid request with payer, positive amount, description, date and sharers is stored."""
    application, _ = app_env
    expense = application.create_expense(valid_request())
    assert expense.id is not None

    stored = application.list_expenses()
    assert len(stored) == 1
    assert stored[0].payer_id == 1
    assert stored[0].amount_rappen == 3000
    assert stored[0].description == "Groceries"
    assert stored[0].date == "2024-05-01"
    assert set(stored[0].shares) == {1, 2, 3}


def test_req_7_amount_may_be_given_in_chf(app_env):
    """REQ-7: the amount is provided in CHF and converted to Rappen without rounding errors."""
    application, _ = app_env
    request = valid_request()
    del request["amount_rappen"]
    request["amount"] = "12.35"
    expense = application.create_expense(request)
    assert expense.amount_rappen == 1235


def test_req_7_payer_can_be_given_as_roster_name(app_env):
    """REQ-7: the payer is one of the flatmates of the stored roster."""
    application, database = app_env
    first = database.list_flatmates()[0]
    expense = application.create_expense(valid_request(payer_id=first.name))
    assert expense.payer_id == first.id


def test_req_8_expense_is_split_equally_among_sharers(app_env):
    """REQ-8: every sharer pays an equal part of the expense."""
    application, _ = app_env
    expense = application.create_expense(valid_request(amount_rappen=900, sharers=[1, 2, 3]))
    assert expense.shares == {1: 300, 2: 300, 3: 300}
    assert sum(expense.shares.values()) == 900


def test_req_8_duplicate_sharers_are_not_double_counted(app_env):
    """REQ-8: a flatmate listed twice as sharer still gets exactly one share."""
    application, _ = app_env
    expense = application.create_expense(valid_request(amount_rappen=1000, sharers=[1, 1, 2]))
    assert len(expense.shares) == 2
    assert sum(expense.shares.values()) == 1000
    assert expense.shares == {1: 500, 2: 500}


def test_req_10_remainder_is_distributed_to_earliest_sharers(app_env):
    """REQ-10: the leftover Rappen go to the earliest sharers and the sum stays exact."""
    application, _ = app_env
    expense = application.create_expense(valid_request(amount_rappen=1000, sharers=[3, 1, 2]))
    assert expense.shares == {1: 334, 2: 333, 3: 333}
    assert sum(expense.shares.values()) == 1000


def test_req_9_amounts_are_stored_as_integer_rappen(app_env):
    """REQ-9: no floating point values are stored, amounts and shares are integers in Rappen."""
    application, _ = app_env
    request = valid_request()
    del request["amount_rappen"]
    request["amount"] = "10.05"
    request["sharers"] = [1, 2]
    expense = application.create_expense(request)
    assert expense.amount_rappen == 1005
    assert isinstance(expense.amount_rappen, int)
    assert expense.shares == {1: 503, 2: 502}
    assert all(isinstance(share, int) for share in expense.shares.values())


def test_req_11_payer_may_be_a_non_sharer(app_env):
    """REQ-11: the payer may pay for others without being a sharer of the expense."""
    application, database = app_env
    flatmates = database.list_flatmates()
    assert len(flatmates) >= 4
    payer = flatmates[3]
    sharers = [flatmates[0].id, flatmates[1].id]
    expense = application.create_expense(
        valid_request(payer_id=payer.id, amount_rappen=3000, sharers=sharers)
    )
    assert expense.payer_id == payer.id
    assert set(expense.shares) == set(sharers)
    assert payer.id not in expense.shares
    assert sum(expense.shares.values()) == 3000


def test_req_11_payer_may_be_a_sharer(app_env):
    """REQ-11: the payer may also be part of the sharer list."""
    application, _ = app_env
    expense = application.create_expense(valid_request(payer_id=2, sharers=[1, 2]))
    assert expense.payer_id == 2
    assert 2 in expense.shares


@pytest.mark.parametrize(
    "overrides",
    [
        {"payer_id": None},
        {"payer_id": True},
        {"payer_id": 999},
        {"payer_id": "nobody"},
        {"amount_rappen": 0},
        {"amount_rappen": -500},
        {"amount_rappen": 1.5},
        {"description": ""},
        {"description": "   "},
        {"description": None},
        {"date": ""},
        {"date": "01.05.2024"},
        {"date": "2024-13-01"},
        {"date": "2024-02-30"},
        {"date": None},
        {"sharers": []},
        {"sharers": [1, 99]},
        {"sharers": "1,2"},
        {"sharers": [True]},
    ],
)
def test_req_12_invalid_request_is_rejected_with_a_validation_error(app_env, overrides):
    """REQ-12: invalid expense requests raise a 400 validation error and are not persisted."""
    application, _ = app_env
    with pytest.raises(ValidationError) as error:
        application.create_expense(valid_request(**overrides))
    assert error.value.status == 400
    assert error.value.message
    assert application.list_expenses() == []


@pytest.mark.parametrize("missing", ["payer_id", "amount_rappen", "description", "date", "sharers"])
def test_req_12_missing_fields_are_rejected(app_env, missing):
    """REQ-12: a missing payer, amount, description, date or sharer list is rejected."""
    application, _ = app_env
    request = valid_request()
    del request[missing]
    with pytest.raises(ValidationError) as error:
        application.create_expense(request)
    assert error.value.status == 400
    assert application.list_expenses() == []


@pytest.mark.parametrize("body", [[], "text", 42, None])
def test_req_12_non_object_body_is_rejected(app_env, body):
    """REQ-12: a request body that is not a JSON object is rejected."""
    application, _ = app_env
    with pytest.raises(ValidationError):
        application.create_expense(body)
    assert application.list_expenses() == []


def test_req_13_created_expense_is_returned_with_a_unique_id(app_env):
    """REQ-13: created expenses are returned including their unique id."""
    application, _ = app_env
    first = application.create_expense(valid_request(description="First"))
    second = application.create_expense(valid_request(description="Second"))
    assert first.id is not None
    assert second.id is not None
    assert first.id != second.id
    payload = first.to_dict()
    assert payload["id"] == first.id
    assert payload["description"] == "First"


def test_req_14_stored_expenses_expose_all_required_fields(app_env):
    """REQ-14: listed expenses carry id, payer, amount, description, date and the sharer list."""
    application, _ = app_env
    application.create_expense(valid_request())
    payload = application.list_expenses()[0].to_dict()
    assert payload["id"] is not None
    assert payload["payer_id"] == 1
    assert payload["amount_rappen"] == 3000
    assert payload["description"] == "Groceries"
    assert payload["date"] == "2024-05-01"
    assert payload["sharers"] == [1, 2, 3]


def test_req_15_expenses_are_listed_most_recent_first(app_env):
    """REQ-15: the expense list is ordered by date, most recent first."""
    application, _ = app_env
    application.create_expense(valid_request(description="January", date="2024-01-15"))
    application.create_expense(valid_request(description="March", date="2024-03-01"))
    application.create_expense(valid_request(description="February", date="2024-02-10"))
    assert [expense.description for expense in application.list_expenses()] == [
        "March",
        "February",
        "January",
    ]


def test_req_16_stored_expense_can_be_deleted(app_env):
    """REQ-16: an existing expense can be deleted by id."""
    application, _ = app_env
    keep = application.create_expense(valid_request(description="Keep"))
    drop = application.create_expense(valid_request(description="Drop"))
    application.delete_expense(drop.id)
    assert [expense.id for expense in application.list_expenses()] == [keep.id]


def test_req_16_no_api_to_modify_an_existing_expense(app_env):
    """REQ-16: editing amount, payer, date, description or sharers is not possible in v1."""
    application, database = app_env
    for name in ("update_expense", "edit_expense", "replace_expense", "modify_expense"):
        assert not hasattr(application, name), name
        assert not hasattr(database, name), name


def test_req_5_no_api_to_add_rename_or_remove_flatmates(app_env):
    """REQ-5: the application layer offers no way to change the roster."""
    application, _ = app_env
    for name in (
        "add_flatmate",
        "create_flatmate",
        "insert_flatmate",
        "rename_flatmate",
        "update_flatmate",
        "delete_flatmate",
        "remove_flatmate",
    ):
        assert not hasattr(application, name), name


def test_req_18_delete_of_unknown_expense_raises_not_found(app_env):
    """REQ-18: deleting an expense id that does not exist is a not-found error."""
    application, _ = app_env
    for expense_id in (999, 0, -1):
        with pytest.raises(NotFoundError) as error:
            application.delete_expense(expense_id)
        assert error.value.status == 404
        assert error.value.message


def test_req_21_deleting_an_expense_updates_every_balance(app_env):
    """REQ-21: after a deletion the balances are recomputed without the deleted expense."""
    application, _ = app_env
    expense = application.create_expense(valid_request(amount_rappen=3000, sharers=[1, 2, 3]))

    before = {balance.flatmate_id: balance.net_rappen for balance in application.get_balances()}
    assert before[1] == 2000
    assert before[2] == -1000
    assert before[3] == -1000
    assert sum(before.values()) == 0

    application.delete_expense(expense.id)

    after = {balance.flatmate_id: balance.net_rappen for balance in application.get_balances()}
    assert all(value == 0 for value in after.values()), after
    assert application.get_settle_up() == []


def test_req_21_settle_up_is_recomputed_without_the_deleted_expense(app_env):
    """REQ-21: after a deletion the settle-up suggestion only covers the remaining expenses."""
    application, database = app_env
    first, second = [flatmate.id for flatmate in database.list_flatmates()[:2]]
    keep = application.create_expense(
        valid_request(payer_id=first, amount_rappen=1000, description="Keep", sharers=[first, second])
    )
    application.create_expense(
        valid_request(payer_id=second, amount_rappen=1000, description="Drop", sharers=[first, second])
    )
    # the two expenses cancel each other out
    assert application.get_settle_up() == []

    application.delete_expense(keep.id)

    transfers = application.get_settle_up()
    assert [(transfer.from_id, transfer.to_id, transfer.amount_rappen) for transfer in transfers] == [
        (first, second, 500)
    ]


def test_req_22_settle_up_suggestions_settle_every_balance_end_to_end(app_env):
    """REQ-22: the suggested settle-up transfers bring every stored balance to zero."""
    application, database = app_env
    first, second, third, fourth = [flatmate.id for flatmate in database.list_flatmates()[:4]]
    application.create_expense(
        valid_request(payer_id=first, amount_rappen=3000, sharers=[first, second, third])
    )
    application.create_expense(
        valid_request(payer_id=second, amount_rappen=1000, description="Pizza", sharers=[second, fourth])
    )

    balances = {balance.flatmate_id: balance.net_rappen for balance in application.get_balances()}
    assert balances[first] == 2000
    assert balances[second] == -500
    assert balances[third] == -1000
    assert balances[fourth] == -500

    transfers = application.get_settle_up()
    assert transfers
    remaining = dict(balances)
    for transfer in transfers:
        assert transfer.amount_rappen > 0
        remaining[transfer.from_id] += transfer.amount_rappen
        remaining[transfer.to_id] -= transfer.amount_rappen
    assert all(amount == 0 for amount in remaining.values()), remaining
    assert sum(transfer.amount_rappen for transfer in transfers) == 2000
    # REQ-23: at most (non-zero balances minus one) transfers
    assert len(transfers) <= 3


def test_req_24_settle_up_ignores_flatmates_with_a_zero_balance(app_env):
    """REQ-24: flatmates with a zero balance never appear in a suggested transfer."""
    application, database = app_env
    first, second, third = [flatmate.id for flatmate in database.list_flatmates()[:3]]
    application.create_expense(
        valid_request(payer_id=first, amount_rappen=2000, sharers=[first, second])
    )
    transfers = application.get_settle_up()
    involved = {transfer.from_id for transfer in transfers} | {transfer.to_id for transfer in transfers}
    assert involved == {first, second}
    assert third not in involved
    assert [(transfer.from_id, transfer.to_id, transfer.amount_rappen) for transfer in transfers] == [
        (second, first, 1000)
    ]


def test_req_22_settle_up_is_delegated_to_the_settlement_calculator(app_env, monkeypatch):
    """REQ-22: ExpenseApp computes the balances and asks SettlementCalculator for the transfers."""
    application, database = app_env
    flatmates = database.list_flatmates()
    first, second = flatmates[0].id, flatmates[1].id
    application.create_expense(
        valid_request(payer_id=first, amount_rappen=3000, sharers=[first, second])
    )

    sentinel = [Transfer(first, second, 42)]
    seen = []

    def fake_suggest_transfers(self, balances):
        seen.append({balance.flatmate_id: balance.net_rappen for balance in balances})
        return sentinel

    monkeypatch.setattr(SettlementCalculator, "suggest_transfers", fake_suggest_transfers)

    assert application.get_settle_up() == sentinel
    assert len(seen) == 1
    expected = {flatmate.id: 0 for flatmate in flatmates}
    expected[first] = 1500
    expected[second] = -1500
    assert seen[0] == expected


def test_req_29_concurrent_creates_are_all_stored_and_balances_stay_consistent(app_env):
    """REQ-29: two expenses created in rapid succession are both stored, balances stay consistent."""
    application, _ = app_env
    failures = []
    created_ids = []
    lock = threading.Lock()

    def worker(index):
        try:
            expense = application.create_expense(
                valid_request(amount_rappen=100 + index, description="Expense %d" % index, sharers=[1, 2])
            )
            with lock:
                created_ids.append(expense.id)
        except Exception as error:  # noqa: BLE001 - collected and asserted below
            with lock:
                failures.append(error)

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert failures == []
    assert len(created_ids) == 20
    assert len(set(created_ids)) == 20
    assert len(application.list_expenses()) == 20

    balances = application.get_balances()
    assert sum(balance.net_rappen for balance in balances) == 0


def test_req_32_expense_payload_has_no_currency_category_or_recurrence_fields(app_env):
    """REQ-32: only CHF is supported, no currency selection, categories, receipts or recurrence."""
    application, _ = app_env
    expense = application.create_expense(valid_request())
    payload = expense.to_dict()
    for key in ("currency", "category", "categories", "receipt", "receipts", "recurring"):
        assert key not in payload, key
    assert payload["amount_chf"] == "30.00"
