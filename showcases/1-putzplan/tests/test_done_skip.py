"""Requirement tests for done/skip reporting (REQ-8, REQ-9, REQ-26)."""

import json
from datetime import datetime

import pytest

from app.chore_service import ChoreService
from app.errors import ChoreError
from app.state_store import JsonStateStore
from app.timeutil import current_iso_week


@pytest.fixture
def data_path(tmp_path):
    return tmp_path / "chores.json"


@pytest.fixture
def service(data_path):
    return ChoreService(JsonStateStore(str(data_path)))


def _assignments(path):
    return json.loads(path.read_text())["assignments"]


def _arrange(service):
    """Create one active housemate, one chore and the current week's assignment."""
    service.add_housemate("Alice")
    service.add_chore("Kitchen")
    service.assign_current_week(False)
    return current_iso_week()


# --------------------------------------------------------------------- REQ-8
def test_req_8_mark_done_records_the_completion_timestamp(service, data_path):
    """REQ-8: marking an assignment done stores the completion timestamp in the history."""
    week = _arrange(service)

    rows = service.mark_done("Alice", "Kitchen", week)

    stored = _assignments(data_path)
    assert len(stored) == 1
    assert stored[0]["status"] == "done"
    assert stored[0]["completed_at"]
    datetime.fromisoformat(stored[0]["completed_at"])
    assert rows[1] == [week, "Kitchen", "Alice", "done"]


def test_req_8_mark_done_accepts_a_lowercase_iso_week(service, data_path):
    """REQ-8: the ISO week argument is normalized before lookup."""
    week = _arrange(service)

    service.mark_done("Alice", "Kitchen", week.lower())

    assert _assignments(data_path)[0]["status"] == "done"


def test_req_8_mark_done_unknown_assignment_fails_without_change(service, data_path):
    """REQ-8/REQ-20: an assignment that does not exist is an error and changes nothing."""
    _arrange(service)
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.mark_done("Alice", "Kitchen", "2020-W01")

    assert data_path.read_bytes() == before


def test_req_8_mark_done_rejects_a_malformed_iso_week(service, data_path):
    """REQ-8/REQ-20: a malformed ISO week is rejected without touching the file."""
    _arrange(service)
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.mark_done("Alice", "Kitchen", "05-2020")

    assert data_path.read_bytes() == before


# --------------------------------------------------------------------- REQ-9
def test_req_9_report_skip_records_the_skip(service, data_path):
    """REQ-9: reporting a skip stores it in the history and in the hall of shame."""
    week = _arrange(service)

    rows = service.report_skip("Alice", "Kitchen", week)

    stored = _assignments(data_path)
    assert len(stored) == 1
    assert stored[0]["status"] == "skipped"
    assert stored[0]["skipped_at"]
    datetime.fromisoformat(stored[0]["skipped_at"])
    assert rows[1] == [week, "Kitchen", "Alice", "skipped"]

    hall = service.get_hall_of_shame()
    assert hall[1][0] == "Alice"
    assert hall[1][1] == 1


def test_req_9_report_skip_unknown_assignment_fails_without_change(service, data_path):
    """REQ-9/REQ-20: skipping a chore that was not assigned is an error, file unchanged."""
    _arrange(service)
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.report_skip("Alice", "Kitchen", "2020-W01")

    assert data_path.read_bytes() == before


def test_req_9_report_skip_unknown_housemate_fails_without_change(service, data_path):
    """REQ-9/REQ-20: skipping for an unknown housemate is an error, file unchanged."""
    week = _arrange(service)
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.report_skip("Nobody", "Kitchen", week)

    assert data_path.read_bytes() == before


def test_req_9_report_skip_rejects_a_malformed_iso_week(service, data_path):
    """REQ-9/REQ-20: a malformed ISO week is rejected without touching the file."""
    _arrange(service)
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.report_skip("Alice", "Kitchen", "2025-W99")

    assert data_path.read_bytes() == before


# -------------------------------------------------------------------- REQ-26
def test_req_26_mark_done_is_accepted_for_a_removed_housemate(service, data_path):
    """REQ-26: completions of already recorded assignments can be reported after removal."""
    week = _arrange(service)
    service.remove_housemate("Alice")

    rows = service.mark_done("Alice", "Kitchen", week)

    stored = _assignments(data_path)
    assert stored[0]["status"] == "done"
    assert stored[0]["completed_at"]
    assert "removed" in rows[1][2].lower()


def test_req_26_skip_is_accepted_for_a_removed_housemate_and_counted(service, data_path):
    """REQ-26: skips reported for a removed housemate count in the hall of shame."""
    week = _arrange(service)
    service.remove_housemate("Alice")

    service.report_skip("Alice", "Kitchen", week)

    assert _assignments(data_path)[0]["status"] == "skipped"
    hall = service.get_hall_of_shame()
    assert hall[1][0] == "Alice"
    assert hall[1][1] == 1
    assert any("removed" in str(cell).lower() for cell in hall[1])
