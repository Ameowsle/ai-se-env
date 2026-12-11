"""Tests for weekly chore swapping (REQ-31, REQ-35..REQ-40)."""

import json

import pytest

from app.cli import FlatShareCLI
from app.errors import FlatShareError
from app.models import Assignment, Chore, Housemate, SkipRecord
from app.report import HallOfShameReport
from app.state import FlatShareState
from app.store import StateStore
from app.week_label import WeekLabel


def run_cli(capsys, argv):
    code = FlatShareCLI().run(argv)
    out, err = capsys.readouterr()
    return code, out, err


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_state(path, state):
    StateStore().save(path, state)


def assignments_by_chore(assignments):
    return {
        assignment.chore_name: assignment.housemate_name
        for assignment in assignments
    }


def json_assignments_by_chore(data, week_label):
    return {
        item["chore_name"]: item["housemate_name"]
        for item in data["assignments"]
        if item["week_label"] == week_label
    }


def snapshot(state):
    return (
        state.active_set_version,
        [(housemate.name, housemate.active) for housemate in state.housemates],
        [(chore.name, chore.active) for chore in state.chores],
        [
            (
                assignment.week_label,
                assignment.housemate_name,
                assignment.chore_name,
                assignment.active_set_version,
            )
            for assignment in state.assignments
        ],
        [
            (skip.week_label, skip.housemate_name, skip.chore_name)
            for skip in state.skips
        ],
        [
            (swap.week_label, swap.housemate_a, swap.housemate_b)
            for swap in state.swaps
        ],
    )


def three_housemate_state():
    state = FlatShareState()
    for name in ("Alice", "Bob", "Carol"):
        state.add_housemate(name)
    for chore in ("Dishes", "Trash", "Vacuum"):
        state.add_chore(chore)
    state.generate_assignments("2024-W01")
    return state


def test_req_35_swap_cli_explicit_week_and_current_week_default(tmp_path, capsys):
    """REQ-35: swap NAME NAME [WEEK] uses the given week or the current ISO week."""
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-housemate", "Bob")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("add-chore", "Trash")[0] == 0
    assert run("generate", "2024-W01")[0] == 0
    assert json_assignments_by_chore(read_json(path), "2024-W01") == {
        "Dishes": "Alice",
        "Trash": "Bob",
    }

    code, out, err = run("swap", "Alice", "Bob", "2024-W01")

    assert code == 0
    assert err == ""
    data = read_json(path)
    assert json_assignments_by_chore(data, "2024-W01") == {
        "Dishes": "Bob",
        "Trash": "Alice",
    }
    assert data["swaps"] == [
        {"week_label": "2024-W01", "housemate_a": "Alice", "housemate_b": "Bob"}
    ]

    current_path = tmp_path / "current.json"

    def current_run(*parts):
        return run_cli(capsys, ["--data-file", str(current_path), *parts])

    assert current_run("add-housemate", "Alice")[0] == 0
    assert current_run("add-housemate", "Bob")[0] == 0
    assert current_run("add-chore", "Dishes")[0] == 0
    assert current_run("add-chore", "Trash")[0] == 0
    assert current_run("generate")[0] == 0

    current_week = WeekLabel.current().as_string()
    assert current_run("swap", "Alice", "Bob")[0] == 0

    current_data = read_json(current_path)
    assert json_assignments_by_chore(current_data, current_week) == {
        "Dishes": "Bob",
        "Trash": "Alice",
    }
    assert current_data["swaps"][0]["week_label"] == current_week


def test_req_38_swap_prints_exchanged_assignments_in_sorted_weekly_table(
    tmp_path, capsys
):
    """REQ-38: a swap displays exchanged assignments under new owners, sorted."""
    path = tmp_path / "data.json"
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_housemate("Bob")
    state.add_chore("Dishes")
    state.add_chore("Trash")
    state.generate_assignments("2024-W01")
    write_state(path, state)

    code, out, err = run_cli(
        capsys, ["--data-file", str(path), "swap", "Alice", "Bob", "2024-W01"]
    )

    assert code == 0
    assert err == ""
    lines = [line for line in out.splitlines() if line.strip()]
    assert lines[0].split() == ["Housemate", "Chore"]
    assert [line.split() for line in lines[2:]] == [
        ["Alice", "Trash"],
        ["Bob", "Dishes"],
    ]


def test_req_38_swap_exchanges_all_assignments_and_preserves_other_weeks():
    """REQ-38: swap exchanges all target-week rows and leaves other state alone."""
    state = FlatShareState()
    for name in ("Alice", "Bob"):
        state.add_housemate(name)
    for chore in ("Dishes", "Trash", "Vacuum"):
        state.add_chore(chore)

    first = state.generate_assignments("2024-W01")
    assert assignments_by_chore(first) == {
        "Dishes": "Alice",
        "Trash": "Bob",
        "Vacuum": "Alice",
    }

    second = state.generate_assignments("2024-W02")
    second_snapshot = [
        (assignment.week_label, assignment.housemate_name, assignment.chore_name)
        for assignment in state.assignments_for("2024-W02")
    ]
    version_before = state.active_set_version
    chores_before = {assignment.chore_name for assignment in first}

    swapped = state.swap_chores("Alice", "Bob", "2024-W01")

    assert state.active_set_version == version_before
    assert assignments_by_chore(swapped) == {
        "Dishes": "Bob",
        "Trash": "Alice",
        "Vacuum": "Bob",
    }
    assert {assignment.chore_name for assignment in swapped} == chores_before
    assert {assignment.week_label for assignment in swapped} == {"2024-W01"}
    assert {assignment.active_set_version for assignment in swapped} == {
        version_before
    }
    assert [
        (assignment.week_label, assignment.housemate_name, assignment.chore_name)
        for assignment in state.assignments_for("2024-W02")
    ] == second_snapshot
    assert len(second) == 3


@pytest.mark.parametrize(
    "housemate_a,housemate_b,week_label",
    [
        ("Alice", "Alice", "2024-W01"),
        ("Alice", "Nobody", "2024-W01"),
        ("Alice", "Carol", "2024-W01"),
        ("Alice", "Bob", "2024-W02"),
    ],
)
def test_req_36_swap_requires_distinct_active_housemates_and_existing_assignments(
    housemate_a, housemate_b, week_label
):
    """REQ-36: reject unless both names are distinct, active, and have assignments."""
    state = three_housemate_state()
    state.remove_housemate("Carol")
    before = snapshot(state)

    with pytest.raises(FlatShareError):
        state.swap_chores(housemate_a, housemate_b, week_label)

    assert snapshot(state) == before


def test_req_36_swap_requires_assignment_for_both_housemates():
    """REQ-36: reject a swap when either housemate has no assignment in the week."""
    state = FlatShareState(
        housemates=[Housemate("Alice"), Housemate("Bob")],
        chores=[Chore("Dishes")],
        assignments=[Assignment("2024-W01", "Alice", "Dishes", 0)],
    )
    before = snapshot(state)

    with pytest.raises(FlatShareError):
        state.swap_chores("Alice", "Bob", "2024-W01")

    assert snapshot(state) == before


def test_req_37_each_housemate_participates_in_at_most_one_swap_per_week():
    """REQ-37: each housemate participates in at most one swap per ISO week."""
    state = three_housemate_state()

    state.swap_chores("Alice", "Bob", "2024-W01")

    assert len(state.swaps) == 1
    swap = state.swaps[0]
    assert (swap.week_label, swap.housemate_a, swap.housemate_b) == (
        "2024-W01",
        "Alice",
        "Bob",
    )

    before = snapshot(state)
    for housemate_a, housemate_b in (("Alice", "Carol"), ("Bob", "Carol")):
        with pytest.raises(FlatShareError):
            state.swap_chores(housemate_a, housemate_b, "2024-W01")
        assert snapshot(state) == before


def test_req_37_cli_second_swap_in_same_week_is_rejected(tmp_path, capsys):
    """REQ-37: the CLI rejects a second swap involving either housemate in a week."""
    path = tmp_path / "data.json"
    write_state(path, three_housemate_state())

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("swap", "Alice", "Bob", "2024-W01")[0] == 0
    before = path.read_text(encoding="utf-8")

    code, out, err = run("swap", "Alice", "Carol", "2024-W01")

    assert code == 1
    assert err.startswith("Error:")
    assert path.read_text(encoding="utf-8") == before


def test_req_39_swapped_skips_move_with_their_chores():
    """REQ-39: skip records travel with their chores in both swap directions."""
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_housemate("Bob")
    state.add_chore("Dishes")
    state.add_chore("Trash")
    state.generate_assignments("2024-W01")
    state.record_skip("Alice", "Dishes", "2024-W01")
    state.record_skip("Bob", "Trash", "2024-W01")

    assert assignments_by_chore(state.assignments_for("2024-W01")) == {
        "Dishes": "Alice",
        "Trash": "Bob",
    }

    state.swap_chores("Alice", "Bob", "2024-W01")

    assert sorted(
        (skip.week_label, skip.housemate_name, skip.chore_name)
        for skip in state.skips
    ) == [
        ("2024-W01", "Alice", "Trash"),
        ("2024-W01", "Bob", "Dishes"),
    ]


def test_req_39_moved_skip_is_counted_under_new_housemate_in_hall_of_shame():
    """REQ-39: a moved skip is counted for the new housemate in the hall of shame."""
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_housemate("Bob")
    state.add_chore("Dishes")
    state.add_chore("Trash")
    state.generate_assignments("2024-W01")
    state.record_skip("Alice", "Dishes", "2024-W01")

    state.swap_chores("Alice", "Bob", "2024-W01")

    assert HallOfShameReport().build(state) == [("Bob", 1)]


def test_req_39_swap_rejects_duplicate_skip_for_new_owner():
    """REQ-39: a swap must not create a duplicate housemate/chore/week skip."""
    state = FlatShareState(
        housemates=[Housemate("Alice"), Housemate("Bob")],
        chores=[Chore("Dishes"), Chore("Trash")],
        assignments=[
            Assignment("2024-W01", "Alice", "Dishes", 0),
            Assignment("2024-W01", "Bob", "Trash", 0),
        ],
        skips=[
            SkipRecord("2024-W01", "Alice", "Dishes"),
            SkipRecord("2024-W01", "Bob", "Dishes"),
        ],
    )
    before = snapshot(state)

    with pytest.raises(FlatShareError):
        state.swap_chores("Alice", "Bob", "2024-W01")

    assert snapshot(state) == before


def test_req_31_invalid_swap_cli_exits_nonzero_and_preserves_state(tmp_path, capsys):
    """REQ-31: invalid swaps report plain text, exit non-zero, and do not save."""
    path = tmp_path / "data.json"
    state = three_housemate_state()
    state.remove_housemate("Carol")
    write_state(path, state)
    before = path.read_text(encoding="utf-8")

    invalid_commands = [
        ("swap", "Alice", "Alice", "2024-W01"),
        ("swap", "Alice", "Nobody", "2024-W01"),
        ("swap", "Alice", "Carol", "2024-W01"),
        ("swap", "Alice", "Bob", "2024-W02"),
    ]

    for command in invalid_commands:
        code, out, err = run_cli(capsys, ["--data-file", str(path), *command])
        assert code == 1
        assert err.startswith("Error:")
        assert path.read_text(encoding="utf-8") == before
