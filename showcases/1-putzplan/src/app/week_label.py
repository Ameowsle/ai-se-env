# Implements: REQ-15, REQ-16, REQ-19, CLS-WeekLabel
import datetime
import re

from .errors import FlatShareError


class WeekLabel:
    _PATTERN = re.compile(r"^(\d{4})-[Ww](\d{2})$")

    def __init__(self, year, week):
        self.year = int(year)
        self.week = int(week)

    @classmethod
    def parse(cls, text):
        if not isinstance(text, str):
            raise FlatShareError("invalid ISO week label")
        match = cls._PATTERN.match(text.strip())
        if match is None:
            raise FlatShareError("invalid ISO week label: %s (expected YYYY-Www)" % text)
        year = int(match.group(1))
        week = int(match.group(2))
        if week < 1 or week > 53:
            raise FlatShareError("invalid ISO week label: %s" % text)
        try:
            datetime.date.fromisocalendar(year, week, 1)
        except ValueError:
            raise FlatShareError("invalid ISO week label: %s" % text)
        return cls(year, week)

    @classmethod
    def current(cls):
        iso = datetime.date.today().isocalendar()
        return cls(iso[0], iso[1])

    def as_string(self):
        return "%04d-W%02d" % (self.year, self.week)
