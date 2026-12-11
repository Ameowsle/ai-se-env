"""Requirement tests for chore management (REQ-3, REQ-4)."""

import json

import pytest

from app.chore import Chore
from app.chore_service import ChoreService
from app.errors import ChoreError
from app.state_store import JsonStateStore


@pytest.fixture
def data_path(tmp_path):
    return tmp_path / "chores.json"


@pytest.fixture
def service(data_path):
    return ChoreService(JsonStateStore(str(data_path)))


def _read(path):
    return json.loads(path.read_text())


def test_req_3_add_chore(service, data_path):
    """REQ-3: provide a CLI command to add a chore with a name."""
    rows = service.add_chore("Kitchen")

    assert _read(data_path)["chores"] == [{"name": "Kitchen"}]
    assert rows[0] == ["chore", "status"]
    assert rows[1] == ["Kitchen", "added"]


def test_req_3_reject_duplicate_chore_case_insensitively(service, data_path):
    """REQ-3: duplicate chore names are rejected case-insensitively."""
    service.add_chore("Kitchen")
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.add_chore("kITchen")

    assert data_path.read_bytes() == before
    assert len(_read(data_path)["chores"]) == 1


def test_req_3_reject_empty_chore_name(service, data_path):
    """REQ-3/REQ-20: a blank chore name is malformed and changes nothing."""
    service.add_chore("Kitchen")
    before = data_path.read_bytes()

    for value in ("", "   ", None):
        with pytest.raises(ChoreError):
            service.add_chore(value)

    assert data_path.read_bytes() == before


def test_req_4_remove_unused_chore(service, data_path):
    """REQ-4: a chore that never appears in the history can be removed."""
    service.add_chore("Kitchen")
    service.add_chore("Bins")

    rows = service.remove_chore("kitchen")

    assert [chore["name"] for chore in _read(data_path)["chores"]] == ["Bins"]
    assert rows[1] == ["Kitchen", "removed"]


def test_req_4_refuse_removal_when_chore_has_history(service, data_path):
    """REQ-4: removing a chore that appears in the assignment history is refused with a reason."""
    service.add_housemate("Alice")
    service.add_chore("Kitchen")
    service.assign_current_week(False)
    before = data_path.read_bytes()

    with pytest.raises(ChoreError) as excinfo:
        service.remove_chore("Kitchen")

    assert "history" in str(excinfo.value).lower()
    assert data_path.read_bytes() == before
    assert _read(data_path)["chores"] == [{"name": "Kitchen"}]


def test_req_4_refuse_removal_when_chore_only_in_old_history(service, data_path):
    """REQ-4: an assignment from a previous week still blocks the removal."""
    data_path.write_text(
        json.dumps(
            {
                "housemates": [{"name": "Alice", "removed_at": None}],
                "chores": [{"name": "Kitchen"}],
                "assignments": [
                    {
                        "iso_week": "2020-W01",
                        "chore": "Kitchen",
                        "housemate": "Alice",
                        "status": "done",
                        "assigned_at": "2020-01-01T10:00:00",
                        "completed_at": "2020-01-02T10:00:00",
                        "skipped_at": None,
                    }
                ],
            }
        )
    )

    with pytest.raises(ChoreError):
        service.remove_chore("Kitchen")

    assert _read(data_path)["chores"] == [{"name": "Kitchen"}]


def test_req_4_remove_unknown_chore_fails_without_change(service, data_path):
    """REQ-4/REQ-20: removing an unknown chore is an error and leaves the file untouched."""
    service.add_chore("Kitchen")
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.remove_chore("Garage")

    assert data_path.read_bytes() == before


def test_req_3_chore_roundtrip():
    """REQ-3: chores serialize and deserialize by name."""
    chore = Chore("Kitchen")

    assert chore.to_dict() == {"name": "Kitchen"}
    assert Chore.from_dict(chore.to_dict()).name == "Kitchen"
    assert Chore.from_dict({}).name == ""
