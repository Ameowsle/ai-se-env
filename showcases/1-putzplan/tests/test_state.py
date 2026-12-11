"""Tests for state rules, validation, and assignment/skip history."""

import pytest

from app.errors import FlatShareError
from app.state import FlatShareState


def test_req_2_add_housemate_trims_name_and_is_active():
    state = FlatShareState()
    housemate = state.add_housemate("  Alice  ")
    assert housemate.name == "Alice"
    assert housemate.active is True
    assert state.active_housemates() == [housemate]


def test_req_2_add_housemate_rejects_empty_and_duplicate_active_names():
    state = FlatShareState()
    state.add_housemate("Alice")

    for bad_name in ("", "   ", "\t\n", 123):
        with pytest.raises(FlatShareError):
            state.add_housemate(bad_name)

    with pytest.raises(FlatShareError):
        state.add_housemate("alice")

    assert len(state.housemates) == 1


def test_req_3_remove_housemate_marks_inactive_and_excludes_from_new_weeks():
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_housemate("Bob")
    state.add_chore("Dishes")

    first = state.generate_assignments("2024-W01")
    assert [(a.housemate_name, a.chore_name) for a in first] == [("Alice", "Dishes")]
    skipped = state.record_skip("Alice", "Dishes", "2024-W01")

    state.remove_housemate("alice")
    assert state.housemates[0].active is False
    assert [h.name for h in state.active_housemates()] == ["Bob"]

    second = state.generate_assignments("2024-W02")
    assert [(a.housemate_name, a.chore_name) for a in second] == [("Bob", "Dishes")]

    assert state.assignments_for("2024-W01")[0].housemate_name == "Alice"
    assert state.skips == [skipped]


def test_req_3_remove_unknown_or_already_inactive_housemate_fails():
    state = FlatShareState()

    with pytest.raises(FlatShareError):
        state.remove_housemate("Nobody")

    state.add_housemate("Alice")
    state.remove_housemate("Alice")

    with pytest.raises(FlatShareError):
        state.remove_housemate("alice")


def test_req_4_add_chore_trims_name_and_rejects_duplicates():
    state = FlatShareState()
    chore = state.add_chore("  Dishes ")
    assert chore.name == "Dishes"
    assert chore.active is True

    for bad_name in ("", "  ", 42):
        with pytest.raises(FlatShareError):
            state.add_chore(bad_name)

    with pytest.raises(FlatShareError):
        state.add_chore("dishes")

    assert len(state.chores) == 1


def test_req_5_remove_chore_marks_inactive_and_excludes_from_new_weeks():
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_chore("Dishes")
    state.add_chore("Trash")

    first = state.generate_assignments("2024-W01")
    assert {a.chore_name for a in first} == {"Dishes", "Trash"}
    state.record_skip("Alice", "Dishes", "2024-W01")

    state.remove_chore("dishes")
    assert state.chores[0].active is False

    second = state.generate_assignments("2024-W02")
    assert {a.chore_name for a in second} == {"Trash"}

    assert {a.chore_name for a in state.assignments_for("2024-W01")} == {
        "Dishes",
        "Trash",
    }
    assert len(state.skips) == 1


def test_req_6_reactivate_housemate_preserves_identity_and_history():
    state = FlatShareState()
    housemate = state.add_housemate("Alice")
    state.add_chore("Dishes")
    state.generate_assignments("2024-W01")
    state.record_skip("Alice", "Dishes", "2024-W01")

    version_before = state.active_set_version
    state.remove_housemate("Alice")
    assert state.active_set_version == version_before + 1

    reactivated = state.add_housemate("alice")
    assert reactivated is housemate
    assert reactivated.active is True
    assert len(state.housemates) == 1
    assert state.active_set_version == version_before + 2
    assert len(state.assignments) == 1
    assert len(state.skips) == 1


def test_req_6_reactivate_chore_preserves_identity_and_history():
    state = FlatShareState()
    state.add_housemate("Alice")
    chore = state.add_chore("Dishes")
    state.generate_assignments("2024-W01")
    state.record_skip("Alice", "Dishes", "2024-W01")

    state.remove_chore("Dishes")
    reactivated = state.add_chore("dishes")
    assert reactivated is chore
    assert reactivated.active is True
    assert len(state.chores) == 1
    assert len(state.assignments) == 1
    assert len(state.skips) == 1


def test_req_9_each_active_chore_assigned_exactly_once():
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_chore("Dishes")
    state.add_chore("Trash")
    state.add_chore("Vacuum")
    state.remove_chore("Vacuum")

    assignments = state.generate_assignments("2024-W01")

    assert len(assignments) == 2
    assert sorted(a.chore_name for a in assignments) == ["Dishes", "Trash"]


def test_req_10_only_active_housemates_receive_chores():
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_housemate("Bob")
    state.add_chore("Dishes")
    state.remove_housemate("Bob")

    assignments = state.generate_assignments("2024-W01")

    assert [a.housemate_name for a in assignments] == ["Alice"]


def test_req_11_generate_without_active_housemates_or_chores_raises_and_leaves_state_unchanged():
    state = FlatShareState()
    state.add_chore("Dishes")
    version = state.active_set_version

    with pytest.raises(FlatShareError):
        state.generate_assignments("2024-W01")

    assert state.assignments == []
    assert state.active_set_version == version

    other = FlatShareState()
    other.add_housemate("Alice")

    with pytest.raises(FlatShareError):
        other.generate_assignments("2024-W01")

    assert other.assignments == []


def test_req_17_generate_existing_week_returns_existing_without_modifying():
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_chore("Dishes")

    first = state.generate_assignments("2024-W01")
    snapshot = [
        (a.week_label, a.housemate_name, a.chore_name, a.active_set_version)
        for a in state.assignments
    ]

    second = state.generate_assignments("2024-W01")

    assert second == first
    assert [
        (a.week_label, a.housemate_name, a.chore_name, a.active_set_version)
        for a in state.assignments
    ] == snapshot


def test_req_18_changing_active_set_does_not_alter_existing_week():
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_housemate("Bob")
    state.add_chore("Dishes")

    state.generate_assignments("2024-W01")
    before = [
        (a.week_label, a.housemate_name, a.chore_name, a.active_set_version)
        for a in state.assignments_for("2024-W01")
    ]

    state.add_housemate("Carol")
    state.generate_assignments("2024-W01")

    after = [
        (a.week_label, a.housemate_name, a.chore_name, a.active_set_version)
        for a in state.assignments_for("2024-W01")
    ]
    assert after == before


def test_req_20_skip_requires_matching_assignment():
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_housemate("Bob")
    state.add_chore("Dishes")
    state.generate_assignments("2024-W01")

    with pytest.raises(FlatShareError):
        state.record_skip("Bob", "Dishes", "2024-W01")

    with pytest.raises(FlatShareError):
        state.record_skip("Alice", "Dishes", "2024-W02")

    assert state.skips == []


def test_req_21_duplicate_skip_for_same_housemate_chore_week_is_rejected():
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_chore("Dishes")
    state.generate_assignments("2024-W01")
    state.record_skip("Alice", "Dishes", "2024-W01")

    with pytest.raises(FlatShareError):
        state.record_skip("alice", "dishes", "2024-W01")

    assert len(state.skips) == 1


def test_req_22_skips_are_independent_per_chore_assignment():
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_chore("Dishes")
    state.add_chore("Trash")
    state.generate_assignments("2024-W01")

    state.record_skip("Alice", "Dishes", "2024-W01")
    state.record_skip("Alice", "Trash", "2024-W01")

    assert [(s.housemate_name, s.chore_name) for s in state.skips] == [
        ("Alice", "Dishes"),
        ("Alice", "Trash"),
    ]


def test_req_25_recorded_skips_do_not_change_future_assignments():
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_housemate("Bob")
    state.add_chore("Dishes")

    first = state.generate_assignments("2024-W01")
    state.record_skip("Alice", "Dishes", "2024-W01")
    second = state.generate_assignments("2024-W02")

    assert [(a.housemate_name, a.chore_name) for a in first] == [("Alice", "Dishes")]
    assert [(a.housemate_name, a.chore_name) for a in second] == [("Bob", "Dishes")]


def test_req_26_removing_entities_keeps_assignment_and_skip_history():
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_chore("Dishes")
    state.generate_assignments("2024-W01")
    state.record_skip("Alice", "Dishes", "2024-W01")

    state.remove_housemate("Alice")
    state.remove_chore("Dishes")

    assert len(state.assignments) == 1
    assert len(state.skips) == 1
    assert state.assignments[0].housemate_name == "Alice"
    assert state.assignments[0].chore_name == "Dishes"
