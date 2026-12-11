"""Requirement tests for the weekly rotation.

REQ-5  one assignment per chore per ISO week, once per week
REQ-6  fair selection: fewest assignments, then oldest last assignment, then name
REQ-14 re-running assign in an assigned week prints the existing assignments
REQ-15 --reassign discards the current week and only uses active housemates
REQ-16 a skip counts toward the assignment count
REQ-25 assigning without an active housemate fails without touching the file
"""

import json

import pytest

from app.assignment import (
    STATUS_ASSIGNED,
    STATUS_DONE,
    STATUS_SKIPPED,
    Assignment,
)
from app.assignment_planner import AssignmentPlanner
from app.chore import Chore
from app.chore_service import ChoreService
from app.chore_state import ChoreState
from app.errors import ChoreError
from app.housemate import Housemate
from app.state_store import JsonStateStore
from app.timeutil import current_iso_week


@pytest.fixture
def data_path(tmp_path):
    return tmp_path / "chores.json"


@pytest.fixture
def service(data_path):
    return ChoreService(JsonStateStore(str(data_path)))


def _read(path):
    return json.loads(path.read_text())


# --------------------------------------------------------------------- REQ-5
def test_req_5_assigns_every_chore_once_for_the_current_week(service, data_path):
    """REQ-5: every chore goes to exactly one active housemate in the current ISO week."""
    service.add_housemate("Alice")
    service.add_housemate("Bob")
    for chore in ("Kitchen", "Bathroom", "Bins"):
        service.add_chore(chore)

    rows = service.assign_current_week(False)

    week = current_iso_week()
    assignments = _read(data_path)["assignments"]
    assert len(assignments) == 3
    assert {entry["chore"] for entry in assignments} == {"Kitchen", "Bathroom", "Bins"}
    assert all(entry["iso_week"] == week for entry in assignments)
    assert {entry["housemate"] for entry in assignments} <= {"Alice", "Bob"}

    assert rows[0] == ["iso_week", "chore", "housemate"]
    assert [row[1] for row in rows[1:]] == ["Bathroom", "Bins", "Kitchen"]
    assert all(row[0] == week for row in rows[1:])


def test_req_5_only_one_assignment_per_chore_and_week(service, data_path):
    """REQ-5: a chore is not assigned twice within the same ISO week."""
    service.add_housemate("Alice")
    service.add_chore("Kitchen")
    service.assign_current_week(False)

    service.assign_current_week(False)

    assignments = _read(data_path)["assignments"]
    assert len(assignments) == 1
    assert len(service.get_current_assignments()) == 2


def test_req_5_plan_week_creates_one_assignment_per_chore():
    """REQ-5: the planner returns one assignment per chore stamped with the current ISO week."""
    state = ChoreState([Housemate("Alice")], [Chore("Kitchen"), Chore("Bins")], [])

    assignments = AssignmentPlanner().plan_week(state)

    week = current_iso_week()
    assert [entry.chore_name for entry in assignments] == ["Kitchen", "Bins"]
    assert all(entry.iso_week == week for entry in assignments)
    assert all(entry.status == STATUS_ASSIGNED for entry in assignments)
    assert all(entry.assigned_at for entry in assignments)
    assert {entry.housemate_name for entry in assignments} == {"Alice"}


# --------------------------------------------------------------------- REQ-6
def test_req_6_prefers_housemate_with_fewest_assignments_of_that_chore():
    """REQ-6: the chore goes to the active housemate with the fewest prior assignments of it."""
    alice, bob = Housemate("Alice"), Housemate("Bob")
    kitchen = Chore("Kitchen")
    history = [
        Assignment("2024-W01", "Kitchen", "Alice", assigned_at="2024-01-01T10:00:00"),
        Assignment("2024-W02", "Kitchen", "Alice", assigned_at="2024-01-08T10:00:00"),
        Assignment("2024-W03", "Kitchen", "Bob", assigned_at="2024-01-15T10:00:00"),
    ]
    state = ChoreState([alice, bob], [kitchen], history)

    assert AssignmentPlanner().select_housemate(state, kitchen).name == "Bob"


def test_req_6_counts_are_per_chore():
    """REQ-6: assignments of other chores do not count against this chore."""
    alice, bob = Housemate("Alice"), Housemate("Bob")
    kitchen, bins = Chore("Kitchen"), Chore("Bins")
    history = [
        Assignment("2024-W0%d" % week, "Bins", "Alice", assigned_at="2024-01-0%dT10:00:00" % week)
        for week in (1, 2, 3, 4, 5)
    ] + [Assignment("2024-W06", "Kitchen", "Bob", assigned_at="2024-02-01T10:00:00")]
    state = ChoreState([alice, bob], [kitchen, bins], history)

    assert AssignmentPlanner().select_housemate(state, kitchen).name == "Alice"
    assert AssignmentPlanner().select_housemate(state, bins).name == "Bob"


def test_req_6_tie_break_is_longest_time_since_last_assignment():
    """REQ-6: on equal counts the housemate whose last assignment is oldest gets the chore."""
    alice, bob = Housemate("Alice"), Housemate("Bob")
    kitchen = Chore("Kitchen")
    history = [
        Assignment("2024-W01", "Kitchen", "Alice", assigned_at="2024-01-01T10:00:00"),
        Assignment("2024-W05", "Kitchen", "Bob", assigned_at="2024-02-01T10:00:00"),
    ]
    state = ChoreState([alice, bob], [kitchen], history)

    # both have one assignment, Alice's was longer ago -> Alice
    assert AssignmentPlanner().select_housemate(state, kitchen).name == "Alice"


def test_req_6_tie_break_is_name():
    """REQ-6: when counts and last assignment times tie, the name decides."""
    state = ChoreState([Housemate("Bob"), Housemate("Alice")], [Chore("Kitchen")], [])

    assert AssignmentPlanner().select_housemate(state, state.chores[0]).name == "Alice"


def test_req_6_removed_housemate_is_never_selected():
    """REQ-6: removed housemates are excluded from selection, however low their count."""
    alice = Housemate("Alice", removed_at="2025-01-01T00:00:00")
    bob = Housemate("Bob")
    kitchen = Chore("Kitchen")
    history = [
        Assignment("2024-W0%d" % week, "Kitchen", "Bob", assigned_at="2024-01-0%dT10:00:00" % week)
        for week in (1, 2, 3)
    ]
    state = ChoreState([alice, bob], [kitchen], history)
    planner = AssignmentPlanner()

    assert planner.select_housemate(state, kitchen).name == "Bob"
    assert [entry.housemate_name for entry in planner.plan_week(state)] == ["Bob"]


def test_req_6_removed_housemate_gets_no_new_assignment_via_service(service, data_path):
    """REQ-6: after a removal plus reassignment only active housemates are assigned."""
    service.add_housemate("Alice")
    service.add_housemate("Bob")
    service.add_chore("Kitchen")
    service.assign_current_week(False)

    service.remove_housemate("Alice")
    service.assign_current_week(True)

    week = current_iso_week()
    current = [entry for entry in _read(data_path)["assignments"] if entry["iso_week"] == week]
    assert {entry["housemate"] for entry in current} == {"Bob"}


def test_req_6_rotation_evens_out_over_many_weeks():
    """REQ-6: every housemate does each chore equally often over time."""
    housemates = [Housemate("Alice"), Housemate("Bob"), Housemate("Carol")]
    chores = [Chore("Kitchen"), Chore("Bins")]
    state = ChoreState(housemates, chores, [])
    planner = AssignmentPlanner()

    for round_number in range(1, 7):
        stamp = "2020-01-%02dT10:00:00" % round_number
        for chore in chores:
            chosen = planner.select_housemate(state, chore)
            state.assignments.append(
                Assignment("2020-W%02d" % round_number, chore.name, chosen.name, assigned_at=stamp)
            )

    for housemate in housemates:
        for chore in chores:
            assert state.assignment_count(housemate.name, chore.name) == 2


# -------------------------------------------------------------------- REQ-14
def test_req_14_repeated_assign_prints_existing_assignments(service, data_path):
    """REQ-14: a second assign in the same week prints the stored assignments unchanged."""
    service.add_housemate("Alice")
    service.add_chore("Kitchen")
    service.add_chore("Bins")
    first = service.assign_current_week(False)
    before = data_path.read_bytes()

    second = service.assign_current_week(False)

    assert second == first
    assert data_path.read_bytes() == before


# -------------------------------------------------------------------- REQ-15
def test_req_15_reassign_replaces_current_week_with_active_housemates(service, data_path):
    """REQ-15: --reassign discards the current week and selects only active housemates."""
    service.add_housemate("Alice")
    service.add_housemate("Bob")
    service.add_chore("Kitchen")
    service.add_chore("Bins")
    service.assign_current_week(False)
    week = current_iso_week()

    service.remove_housemate("Bob")
    rows = service.assign_current_week(True)

    assignments = _read(data_path)["assignments"]
    assert len(assignments) == 2
    assert {entry["housemate"] for entry in assignments} == {"Alice"}
    assert all(entry["iso_week"] == week for entry in assignments)
    assert {row[2] for row in rows[1:]} == {"Alice"}


def test_req_15_reassign_keeps_assignments_of_other_weeks(service, data_path):
    """REQ-15: only the current week is discarded, older history survives."""
    data_path.write_text(
        json.dumps(
            {
                "housemates": [
                    {"name": "Alice", "removed_at": None},
                    {"name": "Bob", "removed_at": None},
                ],
                "chores": [{"name": "Kitchen"}],
                "assignments": [
                    {
                        "iso_week": "2020-W01",
                        "chore": "Kitchen",
                        "housemate": "Bob",
                        "status": "done",
                        "assigned_at": "2020-01-01T10:00:00",
                        "completed_at": "2020-01-01T12:00:00",
                        "skipped_at": None,
                    }
                ],
            }
        )
    )

    service.assign_current_week(False)
    service.assign_current_week(True)

    weeks = [entry["iso_week"] for entry in _read(data_path)["assignments"]]
    assert weeks.count("2020-W01") == 1
    assert weeks.count(current_iso_week()) == 1


# -------------------------------------------------------------------- REQ-16
@pytest.mark.parametrize("status", [STATUS_ASSIGNED, STATUS_DONE, STATUS_SKIPPED])
def test_req_16_every_recorded_status_counts_towards_the_rotation(status):
    """REQ-16: a skipped (and a done) chore counts as an assignment for fairness."""
    alice, bob = Housemate("Alice"), Housemate("Bob")
    kitchen = Chore("Kitchen")
    history = [
        Assignment(
            "2024-W01",
            "Kitchen",
            "Alice",
            status=status,
            assigned_at="2024-01-01T10:00:00",
            completed_at="2024-01-02T10:00:00" if status == STATUS_DONE else None,
            skipped_at="2024-01-02T10:00:00" if status == STATUS_SKIPPED else None,
        )
    ]
    state = ChoreState([alice, bob], [kitchen], history)

    assert state.assignment_count("Alice", "Kitchen") == 1
    assert AssignmentPlanner().select_housemate(state, kitchen).name == "Bob"


# -------------------------------------------------------------------- REQ-25
def test_req_25_assign_without_active_housemate_fails_without_change(service, data_path):
    """REQ-25: assigning with only removed housemates fails and does not modify the file."""
    service.add_housemate("Alice")
    service.add_chore("Kitchen")
    service.remove_housemate("Alice")
    before = data_path.read_bytes()

    with pytest.raises(ChoreError) as excinfo:
        service.assign_current_week(False)

    assert "housemate" in str(excinfo.value).lower()
    assert data_path.read_bytes() == before


def test_req_25_assign_without_any_housemate_fails(service, data_path):
    """REQ-25: assigning with an empty roster fails and creates no assignments."""
    service.add_chore("Kitchen")

    with pytest.raises(ChoreError):
        service.assign_current_week(False)

    assert _read(data_path)["assignments"] == []
