"""Requirement tests for persistence (REQ-11, REQ-12, REQ-21, REQ-22, REQ-23)."""

import io
import json
import os
import time

import pytest

from app.chore_cli import ChoreCli
from app.chore_service import ChoreService
from app.chore_state import ChoreState
from app.housemate import Housemate
from app.state_store import JsonStateStore
from app.timeutil import current_iso_week


# -------------------------------------------------------------------- REQ-11
def test_req_11_full_state_is_persisted_and_reloaded(tmp_path):
    """REQ-11: housemates, chores and the full history live in the JSON file."""
    path = tmp_path / "chores.json"
    service = ChoreService(JsonStateStore(str(path)))
    service.add_housemate("Alice")
    service.add_chore("Kitchen")
    service.assign_current_week(False)
    service.mark_done("Alice", "Kitchen", current_iso_week())

    data = json.loads(path.read_text())
    assert {"housemates", "chores", "assignments"} <= set(data)
    assert data["housemates"] == [{"name": "Alice", "removed_at": None}]
    assert data["chores"] == [{"name": "Kitchen"}]
    entry = data["assignments"][0]
    assert entry["iso_week"] == current_iso_week()
    assert entry["chore"] == "Kitchen"
    assert entry["housemate"] == "Alice"
    assert entry["status"] == "done"
    assert entry["completed_at"]

    reloaded = ChoreService(JsonStateStore(str(path)))
    assert reloaded.get_history()[1] == [current_iso_week(), "Kitchen", "Alice", "done"]


def test_req_11_removed_status_is_persisted(tmp_path):
    """REQ-11: the active/removed status of a housemate survives a reload."""
    path = tmp_path / "chores.json"
    service = ChoreService(JsonStateStore(str(path)))
    service.add_housemate("Alice")
    service.remove_housemate("Alice")

    data = json.loads(path.read_text())
    assert data["housemates"][0]["removed_at"]
    assert JsonStateStore(str(path)).load().active_housemates() == []


def test_req_11_history_is_written_after_every_state_changing_command(tmp_path):
    """REQ-11: every state-changing command is followed by a write to the file."""
    path = tmp_path / "chores.json"
    service = ChoreService(JsonStateStore(str(path)))

    service.add_chore("Kitchen")
    assert len(json.loads(path.read_text())["chores"]) == 1

    service.add_housemate("Alice")
    assert len(json.loads(path.read_text())["housemates"]) == 1

    service.assign_current_week(False)
    assert len(json.loads(path.read_text())["assignments"]) == 1

    service.report_skip("Alice", "Kitchen", current_iso_week())
    assert json.loads(path.read_text())["assignments"][0]["status"] == "skipped"


# -------------------------------------------------------------------- REQ-12
def test_req_12_creates_empty_json_structure_when_missing(tmp_path):
    """REQ-12: a missing data file is created with an empty structure."""
    path = tmp_path / "data" / "chores.json"
    store = JsonStateStore(str(path))
    assert not path.exists()

    state = store.load()

    assert path.exists()
    stored = json.loads(path.read_text())
    assert isinstance(stored, dict)
    assert stored["housemates"] == []
    assert stored["chores"] == []
    assert stored["assignments"] == []
    assert state.housemates == [] and state.chores == [] and state.assignments == []


def test_req_12_first_command_creates_the_file(tmp_path):
    """REQ-12: running a command on a fresh path creates the JSON file."""
    path = tmp_path / "chores.json"
    service = ChoreService(JsonStateStore(str(path)))

    service.get_current_assignments()

    assert path.exists()
    stored = json.loads(path.read_text())
    assert stored["housemates"] == []
    assert stored["chores"] == []
    assert stored["assignments"] == []


# -------------------------------------------------------------------- REQ-21
def test_req_21_state_lives_in_the_file_between_runs(tmp_path):
    """REQ-21: no state is kept in process memory between command invocations."""
    path = str(tmp_path / "chores.json")

    first = ChoreCli(ChoreService(JsonStateStore(path)), stdout=io.StringIO(), stderr=io.StringIO())
    assert first.run(["housemate", "add", "Alice"]) == 0

    second = ChoreCli(ChoreService(JsonStateStore(path)), stdout=io.StringIO(), stderr=io.StringIO())
    assert second.run(["housemate", "remove", "alice"]) == 0

    data = json.loads((tmp_path / "chores.json").read_text())
    assert data["housemates"][0]["name"] == "Alice"
    assert data["housemates"][0]["removed_at"]


# -------------------------------------------------------------------- REQ-22
def test_req_22_save_writes_via_temporary_file_and_rename(tmp_path, monkeypatch):
    """REQ-22: the JSON file is written atomically (temp file in the same directory, then rename)."""
    path = tmp_path / "chores.json"
    store = JsonStateStore(str(path))
    store.save(ChoreState([Housemate("Alice")], [], []))

    calls = []
    real_replace = os.replace

    def spy(source, destination):
        calls.append((source, destination))
        return real_replace(source, destination)

    monkeypatch.setattr("app.state_store.os.replace", spy)

    store.save(ChoreState([Housemate("Bob")], [], []))

    assert len(calls) == 1
    source, destination = calls[0]
    assert os.path.abspath(destination) == os.path.abspath(str(path))
    assert os.path.dirname(os.path.abspath(source)) == os.path.abspath(str(tmp_path))
    assert source != str(path)
    assert not os.path.exists(source)
    assert json.loads(path.read_text())["housemates"] == [{"name": "Bob", "removed_at": None}]


def test_req_22_interrupted_write_keeps_the_previous_file(tmp_path, monkeypatch):
    """REQ-22: a failed write does not corrupt or truncate the existing history."""
    path = tmp_path / "chores.json"
    store = JsonStateStore(str(path))
    store.save(ChoreState([Housemate("Alice")], [], []))
    before = path.read_bytes()

    def broken(source, destination):
        raise OSError("disk full")

    monkeypatch.setattr("app.state_store.os.replace", broken)

    with pytest.raises(OSError):
        store.save(ChoreState([Housemate("Bob")], [], []))

    assert path.read_bytes() == before
    assert [entry.name for entry in tmp_path.iterdir()] == ["chores.json"]


# -------------------------------------------------------------------- REQ-23
def _write_large_history(path, entries=10000, housemate_count=3, chore_count=4):
    housemates = [{"name": "H%d" % index, "removed_at": None} for index in range(housemate_count)]
    chores = [{"name": "C%d" % index} for index in range(chore_count)]
    statuses = ["assigned", "done", "skipped"]
    assignments = []
    for index in range(entries):
        status = statuses[index % 3]
        assignments.append(
            {
                "iso_week": "2020-W%02d" % (index % 50 + 1),
                "chore": chores[index % chore_count]["name"],
                "housemate": housemates[index % housemate_count]["name"],
                "status": status,
                "assigned_at": "2020-01-01T00:00:00.%06d" % (index % 1000000),
                "completed_at": "2020-01-02T00:00:00" if status == "done" else None,
                "skipped_at": "2020-01-02T00:00:00" if status == "skipped" else None,
            }
        )
    path.write_text(json.dumps({"housemates": housemates, "chores": chores, "assignments": assignments}))


def test_req_23_large_history_fixture_has_10000_entries(tmp_path):
    """REQ-23: the performance fixture really contains 10,000 assignment entries."""
    path = tmp_path / "chores.json"
    _write_large_history(path)

    assert len(json.loads(path.read_text())["assignments"]) == 10000


@pytest.mark.parametrize("command", ["history", "hall-of-shame", "fairness", "assign"])
def test_req_23_single_command_finishes_within_a_second(tmp_path, command):
    """REQ-23: any single command completes within 1 second for 10,000 assignments."""
    path = tmp_path / "chores.json"
    _write_large_history(path)
    service = ChoreService(JsonStateStore(str(path)))

    start = time.perf_counter()
    if command == "history":
        service.get_history()
    elif command == "hall-of-shame":
        service.get_hall_of_shame()
    elif command == "fairness":
        service.get_fairness_counts()
    else:
        service.assign_current_week(False)
    elapsed = time.perf_counter() - start

    assert elapsed < 1.0
