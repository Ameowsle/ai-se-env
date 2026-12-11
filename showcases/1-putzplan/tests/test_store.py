"""Tests for JSON persistence, file creation, and atomic writes."""

import json

import pytest

from app.errors import FlatShareError
from app.models import Assignment, Chore, Housemate, SkipRecord, SwapRecord
from app.state import FlatShareState
from app.store import StateStore


def test_req_7_store_round_trips_all_state_in_one_json_file(tmp_path):
    path = tmp_path / "flatshare.json"
    state = FlatShareState(
        active_set_version=7,
        housemates=[Housemate("Alice", True), Housemate("Bob", False)],
        chores=[Chore("Dishes", True), Chore("Trash", False)],
        assignments=[Assignment("2024-W01", "Alice", "Dishes", 7)],
        skips=[SkipRecord("2024-W01", "Alice", "Dishes")],
        swaps=[SwapRecord("2024-W01", "Alice", "Bob")],
    )

    store = StateStore()
    store.save(path, state)

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["active_set_version"] == 7
    assert data["housemates"] == [
        {"name": "Alice", "active": True},
        {"name": "Bob", "active": False},
    ]
    assert data["chores"] == [
        {"name": "Dishes", "active": True},
        {"name": "Trash", "active": False},
    ]
    assert data["assignments"] == [
        {
            "week_label": "2024-W01",
            "housemate_name": "Alice",
            "chore_name": "Dishes",
            "active_set_version": 7,
        }
    ]
    assert data["skips"] == [
        {"week_label": "2024-W01", "housemate_name": "Alice", "chore_name": "Dishes"}
    ]
    assert data["swaps"] == [
        {"week_label": "2024-W01", "housemate_a": "Alice", "housemate_b": "Bob"}
    ]

    loaded = store.load(path)
    assert loaded.active_set_version == 7
    assert [(h.name, h.active) for h in loaded.housemates] == [
        ("Alice", True),
        ("Bob", False),
    ]
    assert [(c.name, c.active) for c in loaded.chores] == [
        ("Dishes", True),
        ("Trash", False),
    ]
    assert [
        (a.week_label, a.housemate_name, a.chore_name, a.active_set_version)
        for a in loaded.assignments
    ] == [("2024-W01", "Alice", "Dishes", 7)]
    assert [(s.week_label, s.housemate_name, s.chore_name) for s in loaded.skips] == [
        ("2024-W01", "Alice", "Dishes")
    ]
    assert [
        (s.week_label, s.housemate_a, s.housemate_b) for s in loaded.swaps
    ] == [("2024-W01", "Alice", "Bob")]


def test_req_8_load_missing_file_creates_empty_data_file(tmp_path):
    path = tmp_path / "flatshare.json"
    assert not path.exists()

    state = StateStore().load(path)

    assert path.exists()
    assert state.housemates == []
    assert state.chores == []
    assert state.assignments == []
    assert state.skips == []
    assert state.swaps == []
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "active_set_version": 0,
        "housemates": [],
        "chores": [],
        "assignments": [],
        "skips": [],
        "swaps": [],
    }


def test_req_7_data_file_without_swaps_loads_as_empty_swap_history(tmp_path):
    """REQ-7: a data file without swap records has an empty swap history."""
    path = tmp_path / "flatshare.json"
    payload = {
        "active_set_version": 2,
        "housemates": [{"name": "Alice", "active": True}],
        "chores": [{"name": "Dishes", "active": True}],
        "assignments": [
            {
                "week_label": "2024-W01",
                "housemate_name": "Alice",
                "chore_name": "Dishes",
                "active_set_version": 2,
            }
        ],
        "skips": [],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    before = path.read_text(encoding="utf-8")

    state = StateStore().load(path)

    assert state.swaps == []
    assert [(h.name, h.active) for h in state.housemates] == [("Alice", True)]
    assert path.read_text(encoding="utf-8") == before


def test_req_37_swap_records_are_persisted_with_week_and_participants(tmp_path):
    """REQ-37: successful swaps are persisted with week and both housemates."""
    path = tmp_path / "flatshare.json"
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_housemate("Bob")
    state.add_chore("Dishes")
    state.add_chore("Trash")
    state.generate_assignments("2024-W01")
    state.swap_chores("Alice", "Bob", "2024-W01")

    store = StateStore()
    store.save(path, state)

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["swaps"] == [
        {"week_label": "2024-W01", "housemate_a": "Alice", "housemate_b": "Bob"}
    ]

    loaded = store.load(path)
    assert [
        (swap.week_label, swap.housemate_a, swap.housemate_b)
        for swap in loaded.swaps
    ] == [("2024-W01", "Alice", "Bob")]
    assert {
        assignment.chore_name: assignment.housemate_name
        for assignment in loaded.assignments
    } == {"Dishes": "Bob", "Trash": "Alice"}


def test_req_26_inactive_entities_and_history_survive_save_and_load(tmp_path):
    path = tmp_path / "flatshare.json"
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_chore("Dishes")
    state.generate_assignments("2024-W01")
    state.record_skip("Alice", "Dishes", "2024-W01")
    state.remove_housemate("Alice")
    state.remove_chore("Dishes")

    store = StateStore()
    store.save(path, state)
    loaded = store.load(path)

    assert [(h.name, h.active) for h in loaded.housemates] == [("Alice", False)]
    assert [(c.name, c.active) for c in loaded.chores] == [("Dishes", False)]
    assert len(loaded.assignments) == 1
    assert len(loaded.skips) == 1


def test_req_26_swap_history_survives_removal_and_save_load(tmp_path):
    """REQ-26: swap, assignment, and inactive-entity history is retained."""
    path = tmp_path / "flatshare.json"
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_housemate("Bob")
    state.add_chore("Dishes")
    state.add_chore("Trash")
    state.generate_assignments("2024-W01")
    state.swap_chores("Alice", "Bob", "2024-W01")
    state.remove_housemate("Alice")
    state.remove_housemate("Bob")
    state.remove_chore("Dishes")
    state.remove_chore("Trash")

    store = StateStore()
    store.save(path, state)
    loaded = store.load(path)

    assert [(h.name, h.active) for h in loaded.housemates] == [
        ("Alice", False),
        ("Bob", False),
    ]
    assert [(c.name, c.active) for c in loaded.chores] == [
        ("Dishes", False),
        ("Trash", False),
    ]
    assert {
        assignment.chore_name: assignment.housemate_name
        for assignment in loaded.assignments
    } == {"Dishes": "Bob", "Trash": "Alice"}
    assert [
        (swap.week_label, swap.housemate_a, swap.housemate_b)
        for swap in loaded.swaps
    ] == [("2024-W01", "Alice", "Bob")]


def test_req_29_save_uses_atomic_temp_file_and_leaves_no_temp_files(tmp_path):
    path = tmp_path / "flatshare.json"

    StateStore().save(path, FlatShareState())

    assert sorted(p.name for p in tmp_path.iterdir()) == ["flatshare.json"]
    assert json.loads(path.read_text(encoding="utf-8"))["housemates"] == []


def test_req_29_interrupted_write_does_not_corrupt_existing_file(tmp_path, monkeypatch):
    path = tmp_path / "flatshare.json"
    path.write_text("ORIGINAL", encoding="utf-8")

    def broken_dump(obj, handle, *args, **kwargs):
        handle.write("PARTIAL")
        raise ValueError("simulated failure")

    monkeypatch.setattr("app.store.json.dump", broken_dump)

    with pytest.raises(FlatShareError):
        StateStore().save(path, FlatShareState())

    assert path.read_text(encoding="utf-8") == "ORIGINAL"
    assert [p.name for p in tmp_path.iterdir()] == ["flatshare.json"]


def test_req_30_invalid_json_is_rejected_without_overwriting(tmp_path):
    path = tmp_path / "flatshare.json"
    path.write_text("{not valid json", encoding="utf-8")

    with pytest.raises(FlatShareError):
        StateStore().load(path)

    assert path.read_text(encoding="utf-8") == "{not valid json"


def test_req_30_non_object_top_level_json_is_rejected(tmp_path):
    path = tmp_path / "flatshare.json"
    path.write_text("[]", encoding="utf-8")

    with pytest.raises(FlatShareError):
        StateStore().load(path)

    assert path.read_text(encoding="utf-8") == "[]"


def test_req_30_unreadable_path_is_rejected(tmp_path):
    directory = tmp_path / "data"
    directory.mkdir()

    with pytest.raises(FlatShareError):
        StateStore().load(directory)
