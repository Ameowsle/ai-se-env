"""Tests for ISO week parsing and interpretation (REQ-15, REQ-16)."""

import datetime

import pytest

from app.errors import FlatShareError
from app.week_label import WeekLabel


def test_req_15_parse_and_format_week_label():
    week = WeekLabel.parse("2024-W01")
    assert week.as_string() == "2024-W01"
    assert week.year == 2024
    assert week.week == 1


def test_req_15_parse_accepts_surrounding_whitespace_and_lowercase_w():
    week = WeekLabel.parse("  2024-w23  ")
    assert week.as_string() == "2024-W23"


def test_req_15_current_week_uses_today_iso_calendar():
    week = WeekLabel.current()
    iso = datetime.date.today().isocalendar()
    assert (week.year, week.week) == (iso.year, iso.week)
    assert week.as_string() == "%04d-W%02d" % (iso.year, iso.week)


@pytest.mark.parametrize(
    "text",
    [
        "2024-01",
        "2024-W1",
        "2024-W001",
        "2024-W00",
        "2024-W54",
        "2021-W53",  # 2021 has only 52 ISO weeks
        "not-a-week",
        "",
        None,
    ],
)
def test_req_16_invalid_iso_week_labels_are_rejected(text):
    with pytest.raises(FlatShareError):
        WeekLabel.parse(text)


def test_req_16_iso_weeks_begin_on_monday_and_end_on_sunday():
    week = WeekLabel.parse("2024-W01")
    monday = datetime.date.fromisocalendar(week.year, week.week, 1)
    sunday = datetime.date.fromisocalendar(week.year, week.week, 7)
    assert monday.weekday() == 0
    assert sunday.weekday() == 6
    assert (sunday - monday).days == 6
