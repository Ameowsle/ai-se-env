"""Tests for deterministic chore rotation and fairness (REQ-9..REQ-14, REQ-33, REQ-34, REQ-40)."""

import pytest

from app.errors import FlatShareError
from app.generator import AssignmentGenerator
from app.models import Chore, Housemate
from app.state import FlatShareState


def test_req_9_generator_assigns_every_active_chore_once():
    housemates = [Housemate("Alice"), Housemate("Bob")]
    chores = [Chore("Dishes"), Chore("Trash"), Chore("Vacuum")]

    result = AssignmentGenerator().generate(
        housemates, chores, [], "2024-W01", 0
    )

    assert len(result) == len(chores)
    assert sorted(a.chore_name for a in result) == ["Dishes", "Trash", "Vacuum"]


def test_req_10_generator_assigns_only_from_the_supplied_active_housemates():
    housemates = [Housemate("Alice", True)]
    chores = [Chore("Dishes")]

    result = AssignmentGenerator().generate(
        housemates, chores, [], "2024-W01", 0
    )

    assert [a.housemate_name for a in result] == ["Alice"]


def test_req_11_generator_rejects_empty_active_sets():
    with pytest.raises(FlatShareError):
        AssignmentGenerator().generate([], [Chore("Dishes")], [], "2024-W01", 0)

    with pytest.raises(FlatShareError):
        AssignmentGenerator().generate([Housemate("Alice")], [], [], "2024-W01", 0)


def test_req_12_rotation_covers_each_housemate_once_per_chore_per_cycle():
    state = FlatShareState()
    for name in ("Alice", "Bob", "Carol"):
        state.add_housemate(name)
    for chore in ("Dishes", "Trash"):
        state.add_chore(chore)

    weeks = ["2024-W01", "2024-W02", "2024-W03"]
    generated = [state.generate_assignments(week) for week in weeks]

    for chore in ("Dishes", "Trash"):
        assigned = [
            next(a.housemate_name for a in week if a.chore_name == chore)
            for week in generated
        ]
        assert sorted(assigned) == ["Alice", "Bob", "Carol"]
        assert len(set(assigned)) == 3


def test_req_13_weekly_load_differs_by_at_most_one():
    state = FlatShareState()
    for name in ("Alice", "Bob", "Carol"):
        state.add_housemate(name)
    for chore in ("Dishes", "Trash", "Vacuum", "Bathroom", "Kitchen"):
        state.add_chore(chore)

    assignments = state.generate_assignments("2024-W01")
    counts = {}
    for assignment in assignments:
        counts[assignment.housemate_name] = counts.get(assignment.housemate_name, 0) + 1

    assert set(counts) == {"Alice", "Bob", "Carol"}
    assert max(counts.values()) - min(counts.values()) <= 1
    assert sum(counts.values()) == 5


def test_req_14_generation_is_deterministic():
    state = FlatShareState()
    for name in ("Alice", "Bob", "Carol"):
        state.add_housemate(name)
    for chore in ("Dishes", "Trash", "Vacuum"):
        state.add_chore(chore)

    first = state.generate_assignments("2024-W01")
    signature = [
        (a.week_label, a.housemate_name, a.chore_name, a.active_set_version)
        for a in first
    ]

    other = FlatShareState()
    for name in ("Alice", "Bob", "Carol"):
        other.add_housemate(name)
    for chore in ("Dishes", "Trash", "Vacuum"):
        other.add_chore(chore)

    second = other.generate_assignments("2024-W01")
    assert [
        (a.week_label, a.housemate_name, a.chore_name, a.active_set_version)
        for a in second
    ] == signature

    assert [
        (a.week_label, a.housemate_name, a.chore_name, a.active_set_version)
        for a in state.generate_assignments("2024-W01")
    ] == signature


def test_req_33_inactive_housemate_occupies_no_rotation_slot_and_no_load():
    state = FlatShareState()
    for name in ("Alice", "Bob", "Carol"):
        state.add_housemate(name)
    for chore in ("Dishes", "Trash"):
        state.add_chore(chore)

    state.generate_assignments("2024-W01")
    state.generate_assignments("2024-W02")
    state.remove_housemate("Carol")

    week3 = state.generate_assignments("2024-W03")
    week4 = state.generate_assignments("2024-W04")

    for week in (week3, week4):
        assert "Carol" not in {a.housemate_name for a in week}
        counts = {}
        for assignment in week:
            counts[assignment.housemate_name] = (
                counts.get(assignment.housemate_name, 0) + 1
            )
        assert max(counts.values()) - min(counts.values()) <= 1

    for chore in ("Dishes", "Trash"):
        assigned = [
            next(a.housemate_name for a in week if a.chore_name == chore)
            for week in (week3, week4)
        ]
        assert sorted(assigned) == ["Alice", "Bob"]


def test_req_34_reactivation_starts_rotation_without_old_credit():
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_housemate("Carol")
    state.add_chore("Dishes")

    assert [
        (a.housemate_name, a.chore_name)
        for a in state.generate_assignments("2024-W01")
    ] == [("Alice", "Dishes")]
    assert [
        (a.housemate_name, a.chore_name)
        for a in state.generate_assignments("2024-W02")
    ] == [("Carol", "Dishes")]

    state.remove_housemate("Carol")
    assert [
        (a.housemate_name, a.chore_name)
        for a in state.generate_assignments("2024-W03")
    ] == [("Alice", "Dishes")]

    state.add_housemate("Carol")

    # If Carol's old rotation credit had been carried over, this week would be Carol's.
    assert [
        (a.housemate_name, a.chore_name)
        for a in state.generate_assignments("2024-W04")
    ] == [("Alice", "Dishes")]
    assert [
        (a.housemate_name, a.chore_name)
        for a in state.generate_assignments("2024-W05")
    ] == [("Carol", "Dishes")]


def test_req_40_post_swap_history_changes_next_rotation():
    """REQ-40: post-swap owners are used as fairness and rotation history."""
    state = FlatShareState()
    for name in ("Alice", "Bob", "Carol"):
        state.add_housemate(name)
    for chore in ("Dishes", "Trash", "Vacuum"):
        state.add_chore(chore)

    first = state.generate_assignments("2024-W01")
    assert {a.chore_name: a.housemate_name for a in first} == {
        "Dishes": "Alice",
        "Trash": "Bob",
        "Vacuum": "Carol",
    }

    state.swap_chores("Alice", "Bob", "2024-W01")

    second = state.generate_assignments("2024-W02")
    assert {a.chore_name: a.housemate_name for a in second} == {
        "Dishes": "Carol",
        "Trash": "Bob",
        "Vacuum": "Alice",
    }
