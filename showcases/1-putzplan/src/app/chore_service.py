# Implements: REQ-1, REQ-2, REQ-3, REQ-4, REQ-5, REQ-7, REQ-8, REQ-9, REQ-10, REQ-13, REQ-14, REQ-15, REQ-16, REQ-17, REQ-19, REQ-24, REQ-25, REQ-26, REQ-27, REQ-28, CLS-ChoreService
'''Use cases: validation, persistence orchestration and plain-text table rows.'''

from .assignment import STATUS_DONE, STATUS_SKIPPED
from .assignment_planner import AssignmentPlanner
from .chore import Chore
from .errors import ChoreError
from .housemate import Housemate
from .state_store import JsonStateStore
from .timeutil import current_iso_week, normalize_iso_week, now_timestamp


def _clean_name(value, kind):
    name = str(value).strip() if value is not None else ''
    if not name:
        raise ChoreError('%s name must not be empty' % (kind,))
    return name


def _normalize_key(value):
    return str(value).strip().lower() if value is not None else ''


class ChoreService:
    def __init__(self, store=None):
        self._store = store if store is not None else JsonStateStore()
        self._planner = AssignmentPlanner()

    def set_store(self, store):
        self._store = store

    def set_data_path(self, path):
        self._store.set_path(path)

    def add_housemate(self, name):
        name = _clean_name(name, 'housemate')
        state = self._load()
        existing = state.find_housemate(name)
        if existing is not None:
            if existing.is_active():
                raise ChoreError('housemate %r already exists' % (existing.name,))
            existing.reactivate()
            self._save(state)
            return [['housemate', 'status'], [existing.name, 'reactivated']]
        state.housemates.append(Housemate(name))
        self._save(state)
        return [['housemate', 'status'], [name, 'added']]

    def remove_housemate(self, name):
        name = _clean_name(name, 'housemate')
        state = self._load()
        housemate = state.find_housemate(name)
        if housemate is None:
            raise ChoreError('unknown housemate %r' % (name,))
        if not housemate.is_active():
            raise ChoreError('housemate %r is already removed' % (housemate.name,))
        housemate.mark_removed(now_timestamp())
        self._save(state)
        return [['housemate', 'status'], [housemate.name, 'removed']]

    def add_chore(self, name):
        name = _clean_name(name, 'chore')
        state = self._load()
        if state.find_chore(name) is not None:
            raise ChoreError('chore %r already exists' % (name,))
        state.chores.append(Chore(name))
        self._save(state)
        return [['chore', 'status'], [name, 'added']]

    def remove_chore(self, name):
        name = _clean_name(name, 'chore')
        state = self._load()
        chore = state.find_chore(name)
        if chore is None:
            raise ChoreError('unknown chore %r' % (name,))
        key = _normalize_key(chore.name)
        if any(_normalize_key(assignment.chore_name) == key for assignment in state.assignments):
            raise ChoreError(
                'chore %r cannot be removed: it appears in the assignment history' % (chore.name,)
            )
        state.chores = [item for item in state.chores if item is not chore]
        self._save(state)
        return [['chore', 'status'], [chore.name, 'removed']]

    def assign_current_week(self, reassign):
        state = self._load()
        if not state.active_housemates():
            raise ChoreError('cannot assign chores: there is no active housemate')
        iso_week = current_iso_week()
        existing = state.current_week_assignments(iso_week)
        if existing and not reassign:
            return self._assignment_rows(existing)
        if existing:
            state.assignments = [
                assignment for assignment in state.assignments if assignment.iso_week != iso_week
            ]
        created = self._planner.plan_week(state)
        state.assignments.extend(created)
        self._save(state)
        return self._assignment_rows(created)

    def get_current_assignments(self):
        state = self._load()
        return self._assignment_rows(state.current_week_assignments(current_iso_week()))

    def swap_chores(self, housemate_a, housemate_b):
        name_a = _clean_name(housemate_a, 'housemate')
        name_b = _clean_name(housemate_b, 'housemate')
        state = self._load()

        first = state.find_housemate(name_a)
        if first is None:
            raise ChoreError('unknown housemate %r' % (name_a,))
        second = state.find_housemate(name_b)
        if second is None:
            raise ChoreError('unknown housemate %r' % (name_b,))
        if not first.is_active():
            raise ChoreError('housemate %r is removed and cannot swap' % (first.name,))
        if not second.is_active():
            raise ChoreError('housemate %r is removed and cannot swap' % (second.name,))
        if _normalize_key(first.name) == _normalize_key(second.name):
            raise ChoreError('cannot swap a housemate with themselves')

        iso_week = current_iso_week()
        week_assignments = state.current_week_assignments(iso_week)
        if not week_assignments:
            raise ChoreError('cannot swap: there are no assignments for %s' % (iso_week,))

        first_key = _normalize_key(first.name)
        second_key = _normalize_key(second.name)
        if not any(_normalize_key(item.housemate_name) == first_key for item in week_assignments):
            raise ChoreError('housemate %r has no assignment in %s' % (first.name, iso_week))
        if not any(_normalize_key(item.housemate_name) == second_key for item in week_assignments):
            raise ChoreError('housemate %r has no assignment in %s' % (second.name, iso_week))
        if state.swapped_this_week(first.name, iso_week):
            raise ChoreError('housemate %r has already swapped in %s' % (first.name, iso_week))
        if state.swapped_this_week(second.name, iso_week):
            raise ChoreError('housemate %r has already swapped in %s' % (second.name, iso_week))

        state.swap_current_week_assignments(first.name, second.name, iso_week)
        state.record_swap(first.name, iso_week)
        state.record_swap(second.name, iso_week)
        self._save(state)
        return self._assignment_rows(state.current_week_assignments(iso_week))

    def mark_done(self, housemate_name, chore_name, iso_week):
        week = normalize_iso_week(iso_week)
        state = self._load()
        assignment = self._require_assignment(state, housemate_name, chore_name, week)
        assignment.status = STATUS_DONE
        assignment.completed_at = now_timestamp()
        assignment.skipped_at = None
        self._save(state)
        return self._status_rows(state, assignment)

    def report_skip(self, housemate_name, chore_name, iso_week):
        week = normalize_iso_week(iso_week)
        state = self._load()
        assignment = self._require_assignment(state, housemate_name, chore_name, week)
        assignment.status = STATUS_SKIPPED
        assignment.skipped_at = now_timestamp()
        assignment.completed_at = None
        self._save(state)
        return self._status_rows(state, assignment)

    def get_hall_of_shame(self):
        state = self._load()
        counts = {}
        fallback_names = {}
        for assignment in state.assignments:
            if assignment.status != STATUS_SKIPPED:
                continue
            key = _normalize_key(assignment.housemate_name)
            if not key:
                continue
            counts[key] = counts.get(key, 0) + 1
            fallback_names.setdefault(key, assignment.housemate_name)

        entries = []
        for key, count in counts.items():
            housemate = state.find_housemate(key)
            if housemate is not None:
                name = housemate.name
                status = '' if housemate.is_active() else 'removed'
            else:
                name = fallback_names.get(key, key)
                status = ''
            entries.append((name, count, status))
        entries.sort(key=lambda entry: (-entry[1], entry[0].lower()))

        rows = [['housemate', 'skips', 'status']]
        for name, count, status in entries:
            rows.append([name, count, status])
        return rows

    def get_history(self):
        state = self._load()
        rows = [['iso_week', 'chore', 'housemate', 'status']]
        ordered = sorted(
            state.assignments,
            key=lambda item: (item.iso_week, item.chore_name.lower(), item.housemate_name.lower()),
        )
        for assignment in ordered:
            rows.append(
                [
                    assignment.iso_week,
                    assignment.chore_name,
                    self._display_name(state, assignment.housemate_name),
                    assignment.status,
                ]
            )
        return rows

    def get_fairness_counts(self):
        state = self._load()
        active = sorted(state.active_housemates(), key=lambda item: item.name.lower())
        rows = [['chore', 'housemate', 'assignments']]
        for chore in state.chores:
            for housemate in active:
                rows.append(
                    [chore.name, housemate.name, state.assignment_count(housemate.name, chore.name)]
                )
        return rows

    def _load(self):
        return self._store.load()

    def _save(self, state):
        self._store.save(state)

    def _require_assignment(self, state, housemate_name, chore_name, iso_week):
        housemate = state.find_housemate(housemate_name)
        if housemate is None:
            raise ChoreError('unknown housemate %r' % (housemate_name,))
        chore = state.find_chore(chore_name)
        if chore is None:
            raise ChoreError('unknown chore %r' % (chore_name,))
        housemate_key = _normalize_key(housemate.name)
        chore_key = _normalize_key(chore.name)
        for assignment in state.assignments:
            if (
                assignment.iso_week == iso_week
                and _normalize_key(assignment.chore_name) == chore_key
                and _normalize_key(assignment.housemate_name) == housemate_key
            ):
                return assignment
        raise ChoreError(
            'no assignment of %r to %r in %s' % (chore.name, housemate.name, iso_week)
        )

    def _display_name(self, state, housemate_name):
        housemate = state.find_housemate(housemate_name)
        if housemate is None:
            return housemate_name
        if housemate.is_active():
            return housemate.name
        return '%s (removed)' % (housemate.name,)

    def _assignment_rows(self, assignments):
        rows = [['iso_week', 'chore', 'housemate']]
        for assignment in sorted(assignments, key=lambda item: item.chore_name.lower()):
            rows.append([assignment.iso_week, assignment.chore_name, assignment.housemate_name])
        return rows

    def _status_rows(self, state, assignment):
        rows = [['iso_week', 'chore', 'housemate', 'status']]
        rows.append(
            [
                assignment.iso_week,
                assignment.chore_name,
                self._display_name(state, assignment.housemate_name),
                assignment.status,
            ]
        )
        return rows
