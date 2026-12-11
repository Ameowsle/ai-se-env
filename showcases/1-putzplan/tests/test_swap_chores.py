"""Requirement tests for the once-per-week chore swap.

REQ-27 swap <housemate_a> <housemate_b> exchanges the two named housemates'
       current-week chore assignments, allows at most one swap per housemate per
       ISO week, and rejects every invalid request (unknown/removed housemate,
       same housemate twice, no current-week assignments, housemate without a
       current-week assignment, already swapped this week) without writing
REQ-5  a swap edits the stored current-week assignments instead of re-planning
REQ-7  the weekly table shows the post-swap pairing
REQ-11 the swap bookkeeping is persisted; a file without markers still loads
REQ-14 re-running assign after a swap prints the post-swap pairing
REQ-20 the CLI exits non-zero and writes to stderr on every swap rejection
REQ-28 fairness and skip counts follow the post-swap holder
"""

import io
import json

import pytest

from app.assignment import Assignment
from app.chore import Chore
from app.chore_cli import ChoreCli
from app.chore_service import ChoreService
from app.chore_state import ChoreState
from app.errors import ChoreError
from app.housemate import Housemate
from app.state_store import JsonStateStore
from app.timeutil import current_iso_week

OLD_WEEK = "2000-W01"


@pytest.fixture
def data_path(tmp_path):
    return tmp_path / "chores.json"


@pytest.fixture
def service(data_path):
    return ChoreService(JsonStateStore(str(data_path)))


def _seed(path, pairings, week=None, housemates=(), history=(), swaps=()):
    """Write a JSON state file and return the state it holds.

    ``pairings`` maps chore name -> housemate name for ``week`` (default: the
    current ISO week); ``housemates`` holds extra ``(name, removed_at)`` records,
    ``history`` holds ``(iso_week, chore, housemate)`` entries from other weeks
    and ``swaps`` holds ``(housemate, iso_week)`` swap markers.
    """
    week = current_iso_week() if week is None else week
    records = []
    seen = set()

    def add(name, removed_at=None):
        key = str(name).strip().lower()
        if key not in seen:
            seen.add(key)
            records.append(Housemate(name, removed_at=removed_at))

    for name, removed_at in housemates:
        add(name, removed_at)
    for _iso_week, _chore, housemate in history:
        add(housemate)
    for housemate in pairings.values():
        add(housemate)

    chores = []
    chore_keys = set()
    for chore in list(pairings) + [item[1] for item in history]:
        key = str(chore).strip().lower()
        if key not in chore_keys:
            chore_keys.add(key)
            chores.append(Chore(chore))

    assignments = [
        Assignment(week, chore, housemate, assigned_at="2025-01-06T10:00:00")
        for chore, housemate in pairings.items()
    ]
    for other_week, chore, housemate in history:
        assignments.append(
            Assignment(other_week, chore, housemate, assigned_at="2000-01-03T10:00:00")
        )

    state = ChoreState(records, chores, assignments)
    for name, iso_week in swaps:
        state.record_swap(name, iso_week)
    JsonStateStore(str(path)).save(state)
    return state


def _pairing(rows):
    """Map chore -> housemate from an assignment table (header row skipped)."""
    return {row[1]: row[2] for row in rows[1:]}


def _stored_pairing(path, week=None):
    week = current_iso_week() if week is None else week
    return {
        entry["chore"]: entry["housemate"]
        for entry in json.loads(path.read_text())["assignments"]
        if entry["iso_week"] == week
    }


def _swap_markers(data):
    """Collect the persisted (housemate, iso_week) swap bookkeeping pairs."""
    pairs = set()
    for marker in data.get("swaps") or []:
        if isinstance(marker, dict):
            name = marker.get("housemate", marker.get("name", ""))
            pairs.add((str(name).strip().lower(), str(marker.get("iso_week", ""))))
    return pairs


def _run(path, argv):
    """Run the CLI against ``path`` (never the working directory)."""
    out, err = io.StringIO(), io.StringIO()
    cli = ChoreCli(ChoreService(JsonStateStore(str(path))), stdout=out, stderr=err)
    code = cli.run(list(argv) + ["--file", str(path)])
    return code, out.getvalue(), err.getvalue()


# -------------------------------------------------------------------- REQ-27
def test_req_27_swap_exchanges_the_two_current_week_assignments(service, data_path):
    """REQ-27: swap A B exchanges the two housemates' current-week chore assignments."""
    week = current_iso_week()
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob"})

    rows = service.swap_chores("Alice", "Bob")

    assert rows[0] == ["iso_week", "chore", "housemate"]
    assert _pairing(rows) == {"Kitchen": "Bob", "Bins": "Alice"}
    assert all(row[0] == week for row in rows[1:])
    assert _stored_pairing(data_path) == {"Kitchen": "Bob", "Bins": "Alice"}


def test_req_27_swap_accepts_names_in_any_case(service, data_path):
    """REQ-27: housemate names are matched case-insensitively and stored canonically."""
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob"})

    rows = service.swap_chores("alice", "BOB")

    assert _pairing(rows) == {"Kitchen": "Bob", "Bins": "Alice"}
    assert _stored_pairing(data_path) == {"Kitchen": "Bob", "Bins": "Alice"}


def test_req_27_swap_exchanges_all_current_week_chores_of_a_housemate(service, data_path):
    """REQ-27: every current-week assignment of the two housemates is exchanged."""
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Alice", "Bathroom": "Bob"})

    service.swap_chores("Alice", "Bob")

    assert _stored_pairing(data_path) == {
        "Kitchen": "Bob",
        "Bins": "Bob",
        "Bathroom": "Alice",
    }


def test_req_27_swap_leaves_other_weeks_untouched(service, data_path):
    """REQ-27: the swap is limited to the current ISO week; older history stays."""
    _seed(
        data_path,
        {"Kitchen": "Alice", "Bins": "Bob"},
        history=[(OLD_WEEK, "Kitchen", "Bob"), (OLD_WEEK, "Bins", "Alice")],
    )

    service.swap_chores("Alice", "Bob")

    stored = json.loads(data_path.read_text())["assignments"]
    old = {
        entry["chore"]: entry["housemate"]
        for entry in stored
        if entry["iso_week"] == OLD_WEEK
    }
    assert old == {"Kitchen": "Bob", "Bins": "Alice"}


def test_req_27_unknown_housemate_is_rejected_without_change(service, data_path):
    """REQ-27/REQ-20: an unknown housemate rejects the swap and leaves the file untouched."""
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob"})
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.swap_chores("Alice", "Carol")
    assert data_path.read_bytes() == before

    with pytest.raises(ChoreError):
        service.swap_chores("Carol", "Alice")
    assert data_path.read_bytes() == before


def test_req_27_removed_housemate_is_rejected_without_change(service, data_path):
    """REQ-27/REQ-20: a removed housemate cannot take part in a swap."""
    _seed(
        data_path,
        {"Kitchen": "Alice", "Bins": "Carol"},
        housemates=[("Carol", "2025-01-01T00:00:00")],
    )
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.swap_chores("Alice", "Carol")

    assert data_path.read_bytes() == before


def test_req_27_same_housemate_twice_is_rejected(service, data_path):
    """REQ-27/REQ-20: naming the same housemate twice (any case) is rejected."""
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob"})
    before = data_path.read_bytes()

    for pair in (("Alice", "Alice"), ("Alice", "alice"), ("ALICE", "aLiCe")):
        with pytest.raises(ChoreError):
            service.swap_chores(*pair)
        assert data_path.read_bytes() == before


def test_req_27_week_without_assignments_is_rejected(service, data_path):
    """REQ-27/REQ-20: the swap is rejected when the current week has no assignments."""
    _seed(
        data_path,
        {"Kitchen": "Alice", "Bins": "Bob"},
        week=OLD_WEEK,
    )
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.swap_chores("Alice", "Bob")

    assert data_path.read_bytes() == before


def test_req_27_housemate_without_current_week_assignment_is_rejected(service, data_path):
    """REQ-27/REQ-20: both housemates need a current-week assignment."""
    _seed(
        data_path,
        {"Kitchen": "Alice"},
        housemates=[("Bob", None)],
        history=[(OLD_WEEK, "Bins", "Bob")],
    )
    before = data_path.read_bytes()

    with pytest.raises(ChoreError):
        service.swap_chores("Alice", "Bob")

    assert data_path.read_bytes() == before


def test_req_27_second_swap_in_the_same_week_is_rejected(service, data_path):
    """REQ-27: at most one swap per housemate per ISO week, for either participant."""
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob", "Bathroom": "Carol"})

    service.swap_chores("Alice", "Bob")
    after_first = data_path.read_bytes()
    assert _stored_pairing(data_path) == {
        "Kitchen": "Bob",
        "Bins": "Alice",
        "Bathroom": "Carol",
    }

    for pair in (("Alice", "Carol"), ("Carol", "Alice"), ("Bob", "Carol"), ("Alice", "Bob")):
        with pytest.raises(ChoreError):
            service.swap_chores(*pair)
        assert data_path.read_bytes() == after_first


def test_req_27_swap_is_allowed_again_in_a_new_iso_week(service, data_path):
    """REQ-27: the once-per-week limit is per ISO week, not per lifetime."""
    _seed(
        data_path,
        {"Kitchen": "Alice", "Bins": "Bob"},
        swaps=[("Alice", OLD_WEEK), ("Bob", OLD_WEEK)],
    )

    rows = service.swap_chores("Alice", "Bob")

    assert _pairing(rows) == {"Kitchen": "Bob", "Bins": "Alice"}


def test_req_27_swap_marker_is_per_housemate_and_iso_week():
    """REQ-27: the state tracks a swap marker per housemate per ISO week."""
    state = ChoreState([Housemate("Alice"), Housemate("Bob")], [Chore("Kitchen")], [])

    assert not state.swapped_this_week("Alice", "2024-W01")

    state.record_swap("Alice", "2024-W01")

    assert state.swapped_this_week("Alice", "2024-W01")
    assert state.swapped_this_week("alice", "2024-W01")
    assert not state.swapped_this_week("Bob", "2024-W01")
    assert not state.swapped_this_week("Alice", "2024-W02")

    restored = ChoreState.from_dict(state.to_dict())
    assert restored.swapped_this_week("Alice", "2024-W01")
    assert not restored.swapped_this_week("Bob", "2024-W01")


# --------------------------------------------------------------------- REQ-5
def test_req_5_swap_edits_the_stored_assignments_instead_of_replanning(service, data_path):
    """REQ-5: a swap rewrites the housemate of the stored current-week assignments."""
    week = current_iso_week()
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob"})
    before = json.loads(data_path.read_text())["assignments"]

    service.swap_chores("Alice", "Bob")

    after = json.loads(data_path.read_text())["assignments"]
    assert len(after) == len(before) == 2
    assert [(entry["iso_week"], entry["chore"]) for entry in after] == [
        (week, "Kitchen"),
        (week, "Bins"),
    ]
    assert [entry["assigned_at"] for entry in after] == [
        entry["assigned_at"] for entry in before
    ]
    assert [entry["housemate"] for entry in after] == ["Bob", "Alice"]


# --------------------------------------------------------------------- REQ-7
def test_req_7_weekly_table_shows_the_post_swap_pairing(service, data_path):
    """REQ-7: the current week table reads the stored (post-swap) pairing."""
    week = current_iso_week()
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob"})

    service.swap_chores("Alice", "Bob")
    reloaded = ChoreService(JsonStateStore(str(data_path)))
    rows = reloaded.get_current_assignments()

    assert rows[0] == ["iso_week", "chore", "housemate"]
    assert _pairing(rows) == {"Kitchen": "Bob", "Bins": "Alice"}
    assert all(row[0] == week for row in rows[1:])


# -------------------------------------------------------------------- REQ-11
def test_req_11_swap_markers_are_persisted_per_housemate_and_week(service, data_path):
    """REQ-11: the swap bookkeeping is stored in the JSON file."""
    week = current_iso_week()
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob"})

    service.swap_chores("Alice", "Bob")

    markers = _swap_markers(json.loads(data_path.read_text()))
    assert ("alice", week) in markers
    assert ("bob", week) in markers


def test_req_11_swap_bookkeeping_survives_a_reload(service, data_path):
    """REQ-11: after reloading the file the once-per-week limit still applies."""
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob"})
    service.swap_chores("Alice", "Bob")
    before = data_path.read_bytes()

    reloaded = ChoreService(JsonStateStore(str(data_path)))
    with pytest.raises(ChoreError):
        reloaded.swap_chores("Alice", "Bob")

    assert data_path.read_bytes() == before


def test_req_11_a_file_without_swap_markers_still_loads_and_allows_a_swap(service, data_path):
    """REQ-11: files written before the swap feature (no markers) are treated as unswapped."""
    week = current_iso_week()
    data_path.write_text(
        json.dumps(
            {
                "housemates": [
                    {"name": "Alice", "removed_at": None},
                    {"name": "Bob", "removed_at": None},
                ],
                "chores": [{"name": "Kitchen"}, {"name": "Bins"}],
                "assignments": [
                    {
                        "iso_week": week,
                        "chore": "Kitchen",
                        "housemate": "Alice",
                        "status": "assigned",
                        "assigned_at": "2025-01-06T10:00:00",
                        "completed_at": None,
                        "skipped_at": None,
                    },
                    {
                        "iso_week": week,
                        "chore": "Bins",
                        "housemate": "Bob",
                        "status": "assigned",
                        "assigned_at": "2025-01-06T10:00:00",
                        "completed_at": None,
                        "skipped_at": None,
                    },
                ],
            }
        )
    )

    rows = service.swap_chores("Alice", "Bob")

    assert _pairing(rows) == {"Kitchen": "Bob", "Bins": "Alice"}


# -------------------------------------------------------------------- REQ-14
def test_req_14_repeated_assign_after_a_swap_prints_the_post_swap_pairing(service, data_path):
    """REQ-14: assign in an assigned week prints the stored (swapped) pairing unchanged."""
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob"})
    service.swap_chores("Alice", "Bob")
    before = data_path.read_bytes()

    rows = service.assign_current_week(False)

    assert _pairing(rows) == {"Kitchen": "Bob", "Bins": "Alice"}
    assert data_path.read_bytes() == before


# -------------------------------------------------------------------- REQ-20
def test_req_27_cli_swap_prints_the_new_pairing_and_exits_zero(tmp_path):
    """REQ-27: the CLI swap succeeds, prints the new pairing and writes nothing to stderr."""
    path = tmp_path / "chores.json"
    _seed(path, {"Kitchen": "Alice", "Bins": "Bob"})

    code, out, err = _run(path, ["swap", "Alice", "Bob"])

    assert code == 0
    assert err == ""
    lines = [line for line in out.splitlines() if line.strip()]
    assert [cell.strip() for cell in lines[0].split(" | ")] == [
        "iso_week",
        "chore",
        "housemate",
    ]
    printed = {}
    for line in lines[2:]:
        cells = [cell.strip() for cell in line.split(" | ")]
        printed[cells[1]] = cells[2]
    assert printed == {"Bins": "Alice", "Kitchen": "Bob"}
    assert _stored_pairing(path) == {"Kitchen": "Bob", "Bins": "Alice"}


def test_req_20_cli_swap_unknown_housemate_is_an_error(tmp_path):
    """REQ-20: an unknown housemate makes the CLI swap exit non-zero without touching the file."""
    path = tmp_path / "chores.json"
    _seed(path, {"Kitchen": "Alice", "Bins": "Bob"})
    before = path.read_bytes()

    code, out, err = _run(path, ["swap", "Alice", "Carol"])

    assert code != 0
    assert err.startswith("error:")
    assert out == ""
    assert path.read_bytes() == before


def test_req_20_cli_swap_removed_housemate_is_an_error(tmp_path):
    """REQ-20: a removed housemate makes the CLI swap exit non-zero without touching the file."""
    path = tmp_path / "chores.json"
    _seed(
        path,
        {"Kitchen": "Alice", "Bins": "Bob"},
        housemates=[("Carol", "2025-01-01T00:00:00")],
        history=[(OLD_WEEK, "Kitchen", "Carol")],
    )
    before = path.read_bytes()

    code, out, err = _run(path, ["swap", "Alice", "Carol"])

    assert code != 0
    assert err.startswith("error:")
    assert out == ""
    assert path.read_bytes() == before


def test_req_20_cli_swap_same_housemate_twice_is_an_error(tmp_path):
    """REQ-20: naming the same housemate twice makes the CLI swap exit non-zero."""
    path = tmp_path / "chores.json"
    _seed(path, {"Kitchen": "Alice", "Bins": "Bob"})
    before = path.read_bytes()

    code, out, err = _run(path, ["swap", "Alice", "alice"])

    assert code != 0
    assert err.startswith("error:")
    assert out == ""
    assert path.read_bytes() == before


def test_req_20_cli_swap_without_current_week_assignments_is_an_error(tmp_path):
    """REQ-20: no current-week assignments makes the CLI swap exit non-zero."""
    path = tmp_path / "chores.json"
    _seed(path, {"Kitchen": "Alice", "Bins": "Bob"}, week=OLD_WEEK)
    before = path.read_bytes()

    code, out, err = _run(path, ["swap", "Alice", "Bob"])

    assert code != 0
    assert err.startswith("error:")
    assert out == ""
    assert path.read_bytes() == before


def test_req_20_cli_swap_twice_in_the_same_week_is_an_error(tmp_path):
    """REQ-20: a second CLI swap in the same ISO week exits non-zero and keeps the file."""
    path = tmp_path / "chores.json"
    _seed(path, {"Kitchen": "Alice", "Bins": "Bob"})
    assert _run(path, ["swap", "Alice", "Bob"])[0] == 0
    before = path.read_bytes()

    code, out, err = _run(path, ["swap", "Alice", "Bob"])

    assert code != 0
    assert err.startswith("error:")
    assert out == ""
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    "arguments",
    [["swap"], ["swap", "Alice"], ["swap", "Alice", "Bob", "Carol"]],
)
def test_req_20_cli_swap_argument_count_is_validated(tmp_path, arguments):
    """REQ-20: swap needs exactly two names; any other count is malformed input."""
    path = tmp_path / "chores.json"
    _seed(path, {"Kitchen": "Alice", "Bins": "Bob"})
    before = path.read_bytes()

    code, out, err = _run(path, arguments)

    assert code != 0
    assert err.startswith("error:")
    assert out == ""
    assert path.read_bytes() == before


# -------------------------------------------------------------------- REQ-28
def test_req_28_fairness_counts_follow_the_post_swap_holder(service, data_path):
    """REQ-28: the swapped week's chores count for the housemates holding them after the swap."""
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob"})

    service.swap_chores("Alice", "Bob")
    counts = {(row[0], row[1]): row[2] for row in service.get_fairness_counts()[1:]}

    assert counts[("Kitchen", "Bob")] == 1
    assert counts[("Kitchen", "Alice")] == 0
    assert counts[("Bins", "Alice")] == 1
    assert counts[("Bins", "Bob")] == 0


def test_req_28_skip_counts_follow_the_post_swap_holder(service, data_path):
    """REQ-28: a skip reported after the swap is attributed to the new holder."""
    week = current_iso_week()
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob"})

    service.swap_chores("Alice", "Bob")
    service.report_skip("Bob", "Kitchen", week)

    hall = service.get_hall_of_shame()
    assert hall[1][0] == "Bob"
    assert hall[1][1] == 1
    assert len(hall) == 2

    with pytest.raises(ChoreError):
        service.mark_done("Alice", "Kitchen", week)


def test_req_28_done_is_reported_for_the_post_swap_holder(service, data_path):
    """REQ-28: completions are reported against the post-swap pairing."""
    week = current_iso_week()
    _seed(data_path, {"Kitchen": "Alice", "Bins": "Bob"})

    service.swap_chores("Alice", "Bob")
    rows = service.mark_done("Alice", "Bins", week)

    assert rows[1] == [week, "Bins", "Alice", "done"]
    stored = {
        entry["chore"]: entry["status"]
        for entry in json.loads(data_path.read_text())["assignments"]
    }
    assert stored == {"Kitchen": "assigned", "Bins": "done"}
