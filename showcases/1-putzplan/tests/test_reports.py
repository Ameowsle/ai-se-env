"""Requirement tests for the plain text report tables (REQ-7, REQ-10, REQ-17, REQ-19)."""

import json

import pytest

from app.chore_service import ChoreService
from app.state_store import JsonStateStore
from app.timeutil import current_iso_week


@pytest.fixture
def data_path(tmp_path):
    return tmp_path / "chores.json"


@pytest.fixture
def service(data_path):
    return ChoreService(JsonStateStore(str(data_path)))


def _write_state(path, housemates=(), chores=(), assignments=()):
    path.write_text(
        json.dumps(
            {
                "housemates": list(housemates),
                "chores": list(chores),
                "assignments": list(assignments),
            }
        )
    )


def _assignment(
    week,
    chore,
    housemate,
    status="assigned",
    assigned_at=None,
    completed_at=None,
    skipped_at=None,
):
    return {
        "iso_week": week,
        "chore": chore,
        "housemate": housemate,
        "status": status,
        "assigned_at": assigned_at,
        "completed_at": completed_at,
        "skipped_at": skipped_at,
    }


def _marks_removed(row):
    return any("removed" in str(cell).lower() for cell in row)


# --------------------------------------------------------------------- REQ-7
def test_req_7_current_week_table_has_one_row_per_chore(service, data_path):
    """REQ-7: the current assignments are printed with ISO week, chore and housemate per chore."""
    service.add_housemate("Alice")
    service.add_chore("Kitchen")
    service.add_chore("Bathroom")
    service.assign_current_week(False)

    rows = service.get_current_assignments()

    week = current_iso_week()
    assert rows[0] == ["iso_week", "chore", "housemate"]
    assert len(rows) == 3
    assert [row[1] for row in rows[1:]] == ["Bathroom", "Kitchen"]
    assert all(row[0] == week for row in rows[1:])
    assert all(row[2] == "Alice" for row in rows[1:])


def test_req_7_current_week_table_is_empty_without_assignments(service, data_path):
    """REQ-7: without assignments for the current week only the header is printed."""
    service.add_housemate("Alice")
    service.add_chore("Kitchen")

    rows = service.get_current_assignments()

    assert rows == [["iso_week", "chore", "housemate"]]


# -------------------------------------------------------------------- REQ-10
def test_req_10_hall_of_shame_lists_skippers_ordered_by_skips_then_name(service, data_path):
    """REQ-10: skippers are listed by skip count descending then name, removed ones marked."""
    _write_state(
        data_path,
        housemates=[
            {"name": "Alice", "removed_at": None},
            {"name": "Bob", "removed_at": None},
            {"name": "Carol", "removed_at": None},
            {"name": "Dave", "removed_at": "2025-02-01T09:00:00"},
        ],
        chores=[{"name": "Kitchen"}, {"name": "Bins"}],
        assignments=[
            _assignment("2024-W01", "Kitchen", "Alice", "skipped", "2024-01-01T08:00:00", None, "2024-01-02T08:00:00"),
            _assignment("2024-W01", "Bins", "Bob", "skipped", "2024-01-01T08:00:00", None, "2024-01-02T08:00:00"),
            _assignment("2024-W02", "Kitchen", "Bob", "skipped", "2024-01-08T08:00:00", None, "2024-01-09T08:00:00"),
            _assignment("2024-W02", "Bins", "Dave", "skipped", "2024-01-08T08:00:00", None, "2024-01-09T08:00:00"),
            _assignment("2024-W03", "Kitchen", "Carol", "done", "2024-01-15T08:00:00", "2024-01-16T08:00:00", None),
            _assignment("2024-W03", "Bins", "Alice", "assigned", "2024-01-15T08:00:00", None, None),
        ],
    )

    rows = service.get_hall_of_shame()

    assert rows[0] == ["housemate", "skips", "status"]
    assert [row[0] for row in rows[1:]] == ["Bob", "Alice", "Dave"]
    assert [row[1] for row in rows[1:]] == [2, 1, 1]
    assert not _marks_removed(rows[1])
    assert not _marks_removed(rows[2])
    assert _marks_removed(rows[3])
    assert "Carol" not in [row[0] for row in rows[1:]]


def test_req_10_hall_of_shame_is_empty_without_skips(service, data_path):
    """REQ-10: housemates without a recorded skip do not appear."""
    service.add_housemate("Alice")
    service.add_chore("Kitchen")
    service.assign_current_week(False)
    service.mark_done("Alice", "Kitchen", current_iso_week())

    assert service.get_hall_of_shame() == [["housemate", "skips", "status"]]


# -------------------------------------------------------------------- REQ-17
def test_req_17_history_lists_every_assignment_with_status(service, data_path):
    """REQ-17: one row per assignment with ISO week, chore, housemate (removed marked) and status."""
    _write_state(
        data_path,
        housemates=[
            {"name": "Alice", "removed_at": None},
            {"name": "Bob", "removed_at": "2025-03-01T09:00:00"},
        ],
        chores=[{"name": "Kitchen"}, {"name": "Bins"}],
        assignments=[
            _assignment("2024-W01", "Kitchen", "Alice", "assigned", "2024-01-01T08:00:00"),
            _assignment("2024-W02", "Kitchen", "Bob", "done", "2024-01-08T08:00:00", "2024-01-09T08:00:00"),
            _assignment("2024-W03", "Bins", "Alice", "skipped", "2024-01-15T08:00:00", None, "2024-01-16T08:00:00"),
        ],
    )

    rows = service.get_history()

    assert rows[0] == ["iso_week", "chore", "housemate", "status"]
    body = rows[1:]
    assert len(body) == 3
    assert {row[0] for row in body} == {"2024-W01", "2024-W02", "2024-W03"}
    assert {row[1] for row in body} == {"Kitchen", "Bins"}
    assert {row[3] for row in body} == {"assigned", "done", "skipped"}

    bob_rows = [row for row in body if "bob" in row[2].lower()]
    assert len(bob_rows) == 1
    assert _marks_removed(bob_rows[0])

    alice_rows = [row for row in body if "alice" in row[2].lower()]
    assert len(alice_rows) == 2
    assert all(not _marks_removed(row) for row in alice_rows)


def test_req_17_history_is_empty_without_assignments(service, data_path):
    """REQ-17: an empty history prints only the header row."""
    service.add_housemate("Alice")

    assert service.get_history() == [["iso_week", "chore", "housemate", "status"]]


# -------------------------------------------------------------------- REQ-19
def test_req_19_fairness_table_shows_counts_per_active_housemate(service, data_path):
    """REQ-19: per-chore assignment counts per active housemate, removed ones excluded."""
    _write_state(
        data_path,
        housemates=[
            {"name": "Alice", "removed_at": None},
            {"name": "Bob", "removed_at": None},
            {"name": "Carol", "removed_at": "2025-01-01T00:00:00"},
        ],
        chores=[{"name": "Kitchen"}, {"name": "Bins"}],
        assignments=[
            _assignment("2024-W01", "Kitchen", "Alice", "done", "2024-01-01T08:00:00", "2024-01-02T08:00:00"),
            _assignment("2024-W02", "Kitchen", "Alice", "skipped", "2024-01-08T08:00:00", None, "2024-01-09T08:00:00"),
            _assignment("2024-W01", "Kitchen", "Bob", "assigned", "2024-01-01T08:00:00"),
            _assignment("2024-W01", "Bins", "Carol", "assigned", "2024-01-01T08:00:00"),
        ],
    )

    rows = service.get_fairness_counts()

    assert rows[0] == ["chore", "housemate", "assignments"]
    assert len(rows) == 5
    assert sorted(rows[1:]) == sorted(
        [
            ["Kitchen", "Alice", 2],
            ["Kitchen", "Bob", 1],
            ["Bins", "Alice", 0],
            ["Bins", "Bob", 0],
        ]
    )
    assert "Carol" not in [row[1] for row in rows[1:]]
