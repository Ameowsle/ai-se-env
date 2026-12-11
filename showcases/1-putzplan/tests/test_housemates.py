"""Requirement tests for housemate management.

REQ-1  add a housemate, reject duplicate names case-insensitively
REQ-2  soft delete keeps name, history and skip record; errors for unknown/removed
REQ-24 re-adding a removed name reactivates the existing record
"""

import json

import pytest

from app.chore_service import ChoreService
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


def _marks_removed(row):
    return any("removed" in str(cell).lower() for cell in row)


def test_req_1_add_housemate(service, data_path):
    """REQ-1: provide a CLI command to add a housemate with a name."""
    rows = service.add_housemate("Alice")

    assert [entry["name"] for entry in _read(data_path)["housemates"]] == ["Alice"]
    assert rows[0] == ["housemate", "status"]
    assert rows[1] == ["Alice", "added"]


def test_req_1_add_housemate_trims_the_name(service, data_path):
    """REQ-1: the housemate is stored under the given (trimmed) name."""
    service.add_housemate("  Alice  ")

    assert _read(data_path)["housemates"] == [{"name": "Alice", "removed_at": None}]


def test_req_1_reject_duplicate_housemate_case_insensitively(service, data_path):
    """REQ-1: duplicate names are rejected case-insensitively."""
    service.add_housemate("Alice")
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.add_housemate("aLiCe")

    assert data_path.read_bytes() == before
    assert len(_read(data_path)["housemates"]) == 1


def test_req_1_reject_empty_housemate_name(service, data_path):
    """REQ-1/REQ-20: a blank name is malformed input and changes nothing."""
    service.add_housemate("Alice")
    before = data_path.read_bytes()

    for value in ("", "   ", None):
        with pytest.raises(ChoreError):
            service.add_housemate(value)

    assert data_path.read_bytes() == before


def test_req_2_housemate_mark_removed_keeps_identity():
    """REQ-2: marking a housemate removed stores the timestamp and keeps the name."""
    housemate = Housemate("Alice")
    assert housemate.is_active() is True

    stamp = "2025-01-06T10:00:00.000000"
    assert housemate.mark_removed(stamp) == stamp

    assert housemate.is_active() is False
    assert housemate.to_dict() == {"name": "Alice", "removed_at": stamp}
    restored = Housemate.from_dict(housemate.to_dict())
    assert restored.name == "Alice"
    assert restored.is_active() is False


def test_req_2_remove_housemate_is_a_soft_delete(service, data_path):
    """REQ-2: removing a housemate marks it removed with a timestamp instead of deleting it."""
    service.add_housemate("Alice")

    rows = service.remove_housemate("Alice")

    stored = _read(data_path)["housemates"]
    assert len(stored) == 1
    assert stored[0]["name"] == "Alice"
    assert stored[0]["removed_at"]
    assert rows[1] == ["Alice", "removed"]
    assert JsonStateStore(str(data_path)).load().active_housemates() == []


def test_req_2_removal_keeps_history_and_skip_record(service, data_path):
    """REQ-2: name, assignment history and hall-of-shame record survive the removal."""
    service.add_housemate("Alice")
    service.add_chore("Kitchen")
    week = current_iso_week()
    service.assign_current_week(False)
    service.report_skip("Alice", "Kitchen", week)

    service.remove_housemate("Alice")

    data = _read(data_path)
    assert len(data["assignments"]) == 1
    assert data["assignments"][0]["housemate"] == "Alice"
    assert data["assignments"][0]["status"] == "skipped"

    hall = service.get_hall_of_shame()
    assert len(hall) == 2
    assert hall[1][0] == "Alice"
    assert hall[1][1] == 1
    assert _marks_removed(hall[1])

    history = service.get_history()
    assert len(history) == 2
    assert "Alice" in history[1][2]
    assert _marks_removed(history[1])


def test_req_2_remove_unknown_housemate_fails_without_change(service, data_path):
    """REQ-2: removing an unknown housemate prints an error and leaves the file untouched."""
    service.add_housemate("Alice")
    before = data_path.read_bytes()

    with pytest.raises(ChoreError) as excinfo:
        service.remove_housemate("Bob")

    assert "unknown" in str(excinfo.value).lower()
    assert data_path.read_bytes() == before


def test_req_2_remove_already_removed_housemate_fails_without_change(service, data_path):
    """REQ-2: removing an already removed housemate is an error and keeps the file."""
    service.add_housemate("Alice")
    service.remove_housemate("Alice")
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.remove_housemate("alice")

    assert data_path.read_bytes() == before


def test_req_24_readding_removed_housemate_reactivates_record(service, data_path):
    """REQ-24: adding a removed name again reactivates the record instead of duplicating it."""
    service.add_housemate("Alice")
    service.remove_housemate("Alice")

    rows = service.add_housemate("ALICE")

    stored = _read(data_path)["housemates"]
    assert len(stored) == 1
    assert stored[0]["name"] == "Alice"
    assert stored[0]["removed_at"] is None
    assert rows[1] == ["Alice", "reactivated"]
    active = JsonStateStore(str(data_path)).load().active_housemates()
    assert [housemate.name for housemate in active] == ["Alice"]


def test_req_24_reactivated_housemate_keeps_skip_count(service, data_path):
    """REQ-24: the history and skip count stay attached to the reactivated name."""
    service.add_housemate("Alice")
    service.add_chore("Kitchen")
    service.assign_current_week(False)
    service.report_skip("Alice", "Kitchen", current_iso_week())
    service.remove_housemate("Alice")

    service.add_housemate("Alice")

    hall = service.get_hall_of_shame()
    assert len(hall) == 2
    assert hall[1][0] == "Alice"
    assert hall[1][1] == 1
    assert not _marks_removed(hall[1])
