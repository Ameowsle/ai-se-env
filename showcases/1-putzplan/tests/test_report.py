"""Tests for the hall-of-shame report."""

from app.models import Assignment, Housemate, SkipRecord
from app.report import HallOfShameReport
from app.state import FlatShareState


def test_req_23_build_sorts_by_descending_count_then_housemate_name():
    state = FlatShareState(
        skips=[
            SkipRecord("2024-W01", "Alice", "Dishes"),
            SkipRecord("2024-W02", "alice", "Trash"),
            SkipRecord("2024-W01", "Bob", "Dishes"),
            SkipRecord("2024-W01", "Carol", "Dishes"),
        ]
    )

    rows = HallOfShameReport().build(state)

    assert rows == [("Alice", 2), ("Bob", 1), ("Carol", 1)]


def test_req_23_render_returns_plain_text_table_with_headers():
    rows = [("Alice", 2), ("Bob", 1)]

    text = HallOfShameReport().render(rows)
    lines = text.splitlines()

    assert lines[0].split() == ["Housemate", "Skips"]
    assert lines[1].startswith("---------")
    assert lines[2].split() == ["Alice", "2"]
    assert lines[3].split() == ["Bob", "1"]


def test_req_23_empty_report_has_headers_only():
    rows = HallOfShameReport().build(FlatShareState())
    assert rows == []

    text = HallOfShameReport().render(rows)
    assert text.splitlines()[0].split() == ["Housemate", "Skips"]


def test_req_24_inactive_housemates_are_included_when_they_have_skips():
    state = FlatShareState(
        housemates=[Housemate("Alice", active=False)],
        skips=[SkipRecord("2024-W01", "Alice", "Dishes")],
    )

    rows = HallOfShameReport().build(state)

    assert rows == [("Alice", 1)]


def test_req_25_report_is_display_only_and_does_not_mutate_state():
    state = FlatShareState(
        active_set_version=3,
        assignments=[Assignment("2024-W01", "Alice", "Dishes", 3)],
        skips=[SkipRecord("2024-W01", "Alice", "Dishes")],
    )
    assignments_before = list(state.assignments)
    skips_before = list(state.skips)
    version_before = state.active_set_version

    report = HallOfShameReport()
    rows = report.build(state)
    text = report.render(rows)

    assert "Alice" in text
    assert state.assignments == assignments_before
    assert state.skips == skips_before
    assert state.active_set_version == version_before


def test_req_39_moved_skip_is_reported_under_new_housemate():
    """REQ-39: the hall of shame counts a swapped skip for its new housemate."""
    state = FlatShareState()
    state.add_housemate("Alice")
    state.add_housemate("Bob")
    state.add_chore("Dishes")
    state.add_chore("Trash")
    state.generate_assignments("2024-W01")
    state.record_skip("Alice", "Dishes", "2024-W01")

    state.swap_chores("Alice", "Bob", "2024-W01")

    rows = HallOfShameReport().build(state)

    assert rows == [("Bob", 1)]
