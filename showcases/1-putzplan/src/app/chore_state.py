# Implements: REQ-6, REQ-11, REQ-16, REQ-21, REQ-27, REQ-28, CLS-ChoreState
'''The complete persisted application state plus read-only query helpers.'''

from .assignment import Assignment
from .chore import Chore
from .errors import ChoreError
from .housemate import Housemate
from .timeutil import now_timestamp


def _normalize(value):
    return str(value).strip().lower() if value is not None else ''


def _name_of(value):
    name = getattr(value, 'name', value)
    return str(name).strip() if name is not None else ''


class ChoreState:
    def __init__(self, housemates=None, chores=None, assignments=None, swaps=None):
        self.housemates = list(housemates) if housemates else []
        self.chores = list(chores) if chores else []
        self.assignments = list(assignments) if assignments else []
        self.swaps = list(swaps) if swaps else []

    def active_housemates(self):
        return [housemate for housemate in self.housemates if housemate.is_active()]

    def find_housemate(self, name):
        key = _normalize(name)
        if not key:
            return None
        for housemate in self.housemates:
            if _normalize(housemate.name) == key:
                return housemate
        return None

    def find_chore(self, name):
        key = _normalize(name)
        if not key:
            return None
        for chore in self.chores:
            if _normalize(chore.name) == key:
                return chore
        return None

    def current_week_assignments(self, iso_week):
        week = str(iso_week) if iso_week is not None else ''
        return [assignment for assignment in self.assignments if assignment.iso_week == week]

    def assignment_count(self, housemate_name, chore_name):
        '''Number of recorded assignments (assigned, done or skipped) for a pair.'''
        housemate_key = _normalize(housemate_name)
        chore_key = _normalize(chore_name)
        count = 0
        for assignment in self.assignments:
            if (
                _normalize(assignment.housemate_name) == housemate_key
                and _normalize(assignment.chore_name) == chore_key
            ):
                count += 1
        return count

    def last_assignment_time(self, housemate_name, chore_name):
        '''Timestamp of the most recent assignment, or empty when never assigned.'''
        housemate_key = _normalize(housemate_name)
        chore_key = _normalize(chore_name)
        latest = ''
        for assignment in self.assignments:
            if (
                _normalize(assignment.housemate_name) == housemate_key
                and _normalize(assignment.chore_name) == chore_key
            ):
                stamp = assignment.assigned_at or ''
                if stamp > latest:
                    latest = stamp
        return latest

    def swapped_this_week(self, housemate_name, iso_week):
        key = _normalize(_name_of(housemate_name))
        week = str(iso_week) if iso_week is not None else ''
        if not key or not week:
            return False
        for marker in self.swaps:
            if not isinstance(marker, dict):
                continue
            if _normalize(marker.get('housemate')) == key and str(marker.get('iso_week')) == week:
                return True
        return False

    def record_swap(self, housemate_name, iso_week):
        marker = {
            'housemate': _name_of(housemate_name),
            'iso_week': str(iso_week),
            'swapped_at': now_timestamp(),
        }
        if not self.swapped_this_week(housemate_name, iso_week):
            self.swaps.append(marker)
        return marker

    def swap_current_week_assignments(self, housemate_a, housemate_b, iso_week):
        key_a = _normalize(_name_of(housemate_a))
        key_b = _normalize(_name_of(housemate_b))
        if not key_a or not key_b:
            raise ChoreError('both housemates are required for a swap')
        if key_a == key_b:
            raise ChoreError('cannot swap a housemate with themselves')

        first = self.find_housemate(_name_of(housemate_a))
        second = self.find_housemate(_name_of(housemate_b))
        display_a = first.name if first is not None else _name_of(housemate_a)
        display_b = second.name if second is not None else _name_of(housemate_b)
        week = str(iso_week)

        a_assignments = [
            assignment
            for assignment in self.assignments
            if assignment.iso_week == week and _normalize(assignment.housemate_name) == key_a
        ]
        b_assignments = [
            assignment
            for assignment in self.assignments
            if assignment.iso_week == week and _normalize(assignment.housemate_name) == key_b
        ]
        if not a_assignments or not b_assignments:
            raise ChoreError('both housemates need a current-week assignment to swap')

        for assignment in a_assignments:
            assignment.set_housemate(display_b)
        for assignment in b_assignments:
            assignment.set_housemate(display_a)
        return a_assignments + b_assignments

    def to_dict(self):
        return {
            'housemates': [housemate.to_dict() for housemate in self.housemates],
            'chores': [chore.to_dict() for chore in self.chores],
            'assignments': [assignment.to_dict() for assignment in self.assignments],
            'swaps': [
                self._marker_to_dict(marker)
                for marker in self.swaps
                if isinstance(marker, dict)
            ],
        }

    @classmethod
    def from_dict(cls, data):
        payload = data if isinstance(data, dict) else {}

        housemates = []
        for item in payload.get('housemates') or []:
            if isinstance(item, dict):
                housemates.append(Housemate.from_dict(item))

        chores = []
        for item in payload.get('chores') or []:
            if isinstance(item, dict):
                chores.append(Chore.from_dict(item))

        assignments = []
        for item in payload.get('assignments') or []:
            if isinstance(item, dict):
                assignments.append(Assignment.from_dict(item))

        swaps = []
        for item in payload.get('swaps') or []:
            if isinstance(item, dict):
                swaps.append(
                    {
                        'housemate': str(item.get('housemate', '')),
                        'iso_week': str(item.get('iso_week', '')),
                        'swapped_at': item.get('swapped_at'),
                    }
                )

        return cls(housemates=housemates, chores=chores, assignments=assignments, swaps=swaps)

    @staticmethod
    def _marker_to_dict(marker):
        return {
            'housemate': str(marker.get('housemate', '')),
            'iso_week': str(marker.get('iso_week', '')),
            'swapped_at': marker.get('swapped_at'),
        }
