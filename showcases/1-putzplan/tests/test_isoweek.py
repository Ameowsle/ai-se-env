"""Requirement tests for ISO week handling (REQ-18)."""

from datetime import date

import pytest

from app.errors import ChoreError
from app.timeutil import current_iso_week, normalize_iso_week


def test_req_18_iso_weeks_run_from_monday_to_sunday():
    """REQ-18: an ISO week starts on Monday and ends on Sunday."""
    assert date(2025, 1, 5).isoweekday() == 7
    assert current_iso_week(date(2025, 1, 5)) == "2025-W01"
    assert current_iso_week(date(2025, 1, 6)) == "2025-W02"
    assert current_iso_week(date(2025, 1, 12)) == "2025-W02"
    assert current_iso_week(date(2025, 1, 13)) == "2025-W03"


def test_req_18_year_boundary_weeks_52_53_and_1():
    """REQ-18: the ISO year of a week may differ from the calendar year."""
    # 2020 has 53 ISO weeks and runs into January 2021
    assert current_iso_week(date(2020, 12, 31)) == "2020-W53"
    assert current_iso_week(date(2021, 1, 1)) == "2020-W53"
    assert current_iso_week(date(2021, 1, 4)) == "2021-W01"
    # 2024-W52 ends on Sunday 2024-12-29, Monday 2024-12-30 is already 2025-W01
    assert current_iso_week(date(2024, 12, 29)) == "2024-W52"
    assert current_iso_week(date(2024, 12, 30)) == "2025-W01"


def test_req_18_current_week_is_derived_from_the_system_date():
    """REQ-18: without an explicit date the system date is used."""
    year, week, _weekday = date.today().isocalendar()

    assert current_iso_week() == "%04d-W%02d" % (year, week)


@pytest.mark.parametrize(
    "given, expected",
    [
        ("2025-W01", "2025-W01"),
        ("2025-w1", "2025-W01"),
        (" 2020-w53 ", "2020-W53"),
        ("2025-W07", "2025-W07"),
    ],
)
def test_req_18_normalize_accepts_valid_weeks(given, expected):
    """REQ-18: user input is validated and normalized to YYYY-Www."""
    assert normalize_iso_week(given) == expected


@pytest.mark.parametrize(
    "given",
    ["2025W01", "2025-W00", "2025-W54", "2021-W53", "W01", "", None, "2025-Wxx", "01-2025"],
)
def test_req_18_normalize_rejects_invalid_weeks(given):
    """REQ-18: non existing weeks and malformed input are rejected."""
    with pytest.raises(ChoreError):
        normalize_iso_week(given)
