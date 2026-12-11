# Implements: REQ-18, CLS-AssignmentPlanner, CLS-ChoreService
"""ISO week helpers.

ISO weeks run from Monday to Sunday; ``date.isocalendar`` already implements
that definition, including the year boundary weeks 52/53 and week 1.
"""

import re
from datetime import date, datetime

from .errors import ChoreError

_ISO_WEEK_PATTERN = re.compile(r"^(\d{4})-W(\d{1,2})$")


def now_timestamp():
    """Return a sortable, microsecond precise timestamp string."""
    return datetime.now().isoformat(timespec="microseconds")


def current_iso_week(today=None):
    """Return the current ISO week as ``YYYY-Www`` (derived from the system date)."""
    current = today if today is not None else date.today()
    iso_year, iso_week, _weekday = current.isocalendar()
    return "%04d-W%02d" % (iso_year, iso_week)


def normalize_iso_week(value):
    """Validate and normalize user input such as ``2025-w1`` to ``2025-W01``."""
    text = str(value).strip().upper() if value is not None else ""
    match = _ISO_WEEK_PATTERN.match(text)
    if not match:
        raise ChoreError("invalid ISO week '%s', expected a value like 2025-W01" % (value,))
    year = int(match.group(1))
    week = int(match.group(2))
    try:
        date.fromisocalendar(year, week, 1)
    except ValueError:
        raise ChoreError("invalid ISO week '%s': %d has no week %d" % (value, year, week)) from None
    return "%04d-W%02d" % (year, week)
