"""Tests for the SQLite persistence layer.

REQ-4  roster of 4-6 flatmates pre-populated in the database, exposed with id and name
REQ-5  no operation to add, rename or remove flatmates
REQ-13 each expense is persisted with a unique id
REQ-14 all stored expenses expose id, payer, amount, description, date and sharers
REQ-16 an expense can be deleted by id
REQ-25 data survives a restart of the server process
"""

import pytest

from app.database import Database
from app.models import Expense


@pytest.fixture()
def database(tmp_path):
    db = Database(tmp_path / "expenses.db")
    try:
        yield db
    finally:
        db.close()


def make_expense(payer_id=1, amount_rappen=1000, description="Groceries", date="2024-05-01", shares=None):
    return Expense(
        payer_id=payer_id,
        amount_rappen=amount_rappen,
        description=description,
        date=date,
        shares={1: 500, 2: 500} if shares is None else shares,
    )


def test_req_4_creates_database_file_with_prepopulated_roster(tmp_path):
    """REQ-4: setup creates the SQLite file and pre-populates a roster of 4 to 6 flatmates."""
    path = tmp_path / "expenses.db"
    assert not path.exists()
    db = Database(path)
    try:
        assert path.exists()
        flatmates = db.list_flatmates()
        assert 4 <= len(flatmates) <= 6
        assert all(isinstance(flatmate.id, int) for flatmate in flatmates)
        assert all(flatmate.name.strip() for flatmate in flatmates)
        assert len({flatmate.name for flatmate in flatmates}) == len(flatmates)
        assert [flatmate.id for flatmate in flatmates] == sorted(flatmate.id for flatmate in flatmates)
    finally:
        db.close()


def test_req_4_flatmates_are_exposed_with_id_and_name(database):
    """REQ-4: each roster entry exposes exactly an id and a name."""
    flatmates = database.list_flatmates()
    assert flatmates
    for flatmate in flatmates:
        assert set(flatmate.to_dict()) == {"id", "name"}
        assert flatmate.to_dict()["id"] == flatmate.id
        assert flatmate.to_dict()["name"] == flatmate.name


def test_req_5_database_has_no_flatmate_mutation_operations(database):
    """REQ-5: the persistence layer offers no way to add, rename or remove flatmates."""
    for name in (
        "add_flatmate",
        "insert_flatmate",
        "create_flatmate",
        "rename_flatmate",
        "update_flatmate",
        "delete_flatmate",
        "remove_flatmate",
    ):
        assert not hasattr(database, name), name


def test_req_13_insert_expense_returns_unique_id_and_persists_all_fields(database):
    """REQ-13: an expense is persisted with a unique id together with payer, amount, description, date and shares."""
    first_id = database.insert_expense(make_expense(description="Groceries"))
    second_id = database.insert_expense(
        make_expense(description="Pizza", date="2024-05-02", amount_rappen=2500, shares={2: 2500})
    )
    assert isinstance(first_id, int) and isinstance(second_id, int)
    assert first_id != second_id

    stored = database.get_expense(first_id)
    assert stored is not None
    assert stored.id == first_id
    assert stored.payer_id == 1
    assert stored.amount_rappen == 1000
    assert stored.description == "Groceries"
    assert stored.date == "2024-05-01"
    assert stored.shares == {1: 500, 2: 500}

    assert database.get_expense(99999) is None


def test_req_14_list_expenses_returns_all_expenses_most_recent_first(database):
    """REQ-14: all stored expenses are returned, ordered by date with the most recent first."""
    database.insert_expense(make_expense(description="January", date="2024-01-15"))
    database.insert_expense(make_expense(description="March", date="2024-03-01"))
    database.insert_expense(make_expense(description="February", date="2024-02-10"))

    expenses = database.list_expenses()
    assert [expense.description for expense in expenses] == ["March", "February", "January"]

    payload = expenses[0].to_dict()
    for key in ("id", "payer_id", "amount_rappen", "description", "date", "sharers"):
        assert key in payload, key
    assert payload["sharers"] == [1, 2]


def test_req_16_delete_expense_removes_it_and_its_shares(database):
    """REQ-16: a stored expense can be deleted by id, including its shares."""
    expense_id = database.insert_expense(make_expense())
    assert database.delete_expense(expense_id) == 1
    assert database.get_expense(expense_id) is None
    assert database.list_expenses() == []
    # deleting an already deleted expense reports that nothing was removed
    assert database.delete_expense(expense_id) == 0


def test_req_16_delete_only_removes_the_requested_expense(database):
    """REQ-16: deleting one expense leaves the other expenses untouched."""
    keep = database.insert_expense(make_expense(description="Keep"))
    drop = database.insert_expense(make_expense(description="Drop"))
    assert database.delete_expense(drop) == 1
    assert [expense.id for expense in database.list_expenses()] == [keep]
    assert database.get_expense(keep).description == "Keep"


def test_req_25_expenses_and_roster_survive_a_restart(tmp_path):
    """REQ-25: after closing and reopening the database file all data is identical."""
    path = tmp_path / "expenses.db"
    first = Database(path)
    expense_id = first.insert_expense(make_expense(description="Groceries", shares={1: 500, 2: 500}))
    roster_before = [flatmate.to_dict() for flatmate in first.list_flatmates()]
    expenses_before = [expense.to_dict() for expense in first.list_expenses()]
    first.close()

    second = Database(path)
    try:
        assert [flatmate.to_dict() for flatmate in second.list_flatmates()] == roster_before
        assert [expense.to_dict() for expense in second.list_expenses()] == expenses_before
        assert second.get_expense(expense_id).description == "Groceries"
    finally:
        second.close()
