# Implements: REQ-2, REQ-3, REQ-4, REQ-5, REQ-6, REQ-9, REQ-11, REQ-12, REQ-17, REQ-18, REQ-20, REQ-21, REQ-33, REQ-34, REQ-35, REQ-36, REQ-37, REQ-38, REQ-39, REQ-40, CLS-FlatShareState
from .errors import FlatShareError
from .generator import AssignmentGenerator
from .models import Assignment, Chore, Housemate, SkipRecord, SwapRecord
from .week_label import WeekLabel


class FlatShareState:
    def __init__(
        self,
        active_set_version=0,
        housemates=None,
        chores=None,
        assignments=None,
        skips=None,
        swaps=None,
    ):
        self.active_set_version = int(active_set_version)
        self.housemates = list(housemates) if housemates is not None else []
        self.chores = list(chores) if chores is not None else []
        self.assignments = list(assignments) if assignments is not None else []
        self.skips = list(skips) if skips is not None else []
        self.swaps = list(swaps) if swaps is not None else []

    def add_housemate(self, name):
        clean_name = _clean_name(name, "housemate")
        existing = self._find_housemate(clean_name)
        if existing is not None:
            if existing.active:
                raise FlatShareError("housemate already active: %s" % clean_name)
            existing.reactivate()
            self.bump_active_set_version()
            return existing

        housemate = Housemate(clean_name)
        self.housemates.append(housemate)
        self.bump_active_set_version()
        return housemate

    def remove_housemate(self, name):
        clean_name = _clean_name(name, "housemate")
        existing = self._find_housemate(clean_name)
        if existing is None:
            raise FlatShareError("unknown housemate: %s" % clean_name)
        if not existing.active:
            raise FlatShareError("housemate is not active: %s" % clean_name)

        existing.deactivate()
        self.bump_active_set_version()
        return existing

    def add_chore(self, name):
        clean_name = _clean_name(name, "chore")
        existing = self._find_chore(clean_name)
        if existing is not None:
            if existing.active:
                raise FlatShareError("chore already active: %s" % clean_name)
            existing.reactivate()
            self.bump_active_set_version()
            return existing

        chore = Chore(clean_name)
        self.chores.append(chore)
        self.bump_active_set_version()
        return chore

    def remove_chore(self, name):
        clean_name = _clean_name(name, "chore")
        existing = self._find_chore(clean_name)
        if existing is None:
            raise FlatShareError("unknown chore: %s" % clean_name)
        if not existing.active:
            raise FlatShareError("chore is not active: %s" % clean_name)

        existing.deactivate()
        self.bump_active_set_version()
        return existing

    def assignments_for(self, week_label):
        week_text = _week_text(week_label)
        return [
            assignment
            for assignment in self.assignments
            if assignment.week_label == week_text
        ]

    def generate_assignments(self, week_label):
        week_text = WeekLabel.parse(_week_text(week_label)).as_string()
        existing = self.assignments_for(week_text)
        if existing:
            return existing

        active_housemates = self.active_housemates()
        active_chores = self.active_chores()
        if not active_housemates:
            raise FlatShareError("cannot generate assignments: no active housemates")
        if not active_chores:
            raise FlatShareError("cannot generate assignments: no active chores")

        history = self.history_for_active_set()
        generated = AssignmentGenerator().generate(
            active_housemates,
            active_chores,
            history,
            week_text,
            self.active_set_version,
        )
        self.assignments.extend(generated)
        return generated

    def record_skip(self, housemate_name, chore_name, week_label):
        week_text = WeekLabel.parse(_week_text(week_label)).as_string()
        housemate_key = housemate_name.casefold()
        chore_key = chore_name.casefold()

        assignment = None
        for candidate in self.assignments:
            if candidate.week_label != week_text:
                continue
            if candidate.housemate_name.casefold() != housemate_key:
                continue
            if candidate.chore_name.casefold() != chore_key:
                continue
            assignment = candidate
            break

        if assignment is None:
            raise FlatShareError(
                "no assignment for %s / %s in %s"
                % (housemate_name, chore_name, week_text)
            )

        for skip in self.skips:
            if skip.week_label != week_text:
                continue
            if skip.housemate_name.casefold() != assignment.housemate_name.casefold():
                continue
            if skip.chore_name.casefold() != assignment.chore_name.casefold():
                continue
            raise FlatShareError(
                "skip already recorded for %s / %s in %s"
                % (assignment.housemate_name, assignment.chore_name, week_text)
            )

        record = SkipRecord(
            week_text,
            assignment.housemate_name,
            assignment.chore_name,
        )
        self.skips.append(record)
        return record

    def swap_chores(self, housemate_a, housemate_b, week_label):
        self.validate_swap(housemate_a, housemate_b, week_label)

        week_text = WeekLabel.parse(_week_text(week_label)).as_string()
        entity_a = self._find_housemate(_clean_name(housemate_a, "housemate"))
        entity_b = self._find_housemate(_clean_name(housemate_b, "housemate"))
        a_key = entity_a.name.casefold()
        b_key = entity_b.name.casefold()

        week_assignments = self.assignments_for(week_text)
        a_assignments = [
            assignment
            for assignment in week_assignments
            if assignment.housemate_name.casefold() == a_key
        ]
        b_assignments = [
            assignment
            for assignment in week_assignments
            if assignment.housemate_name.casefold() == b_key
        ]
        a_chore_keys = {
            assignment.chore_name.casefold() for assignment in a_assignments
        }
        b_chore_keys = {
            assignment.chore_name.casefold() for assignment in b_assignments
        }

        for assignment in a_assignments:
            assignment.reassign(entity_b.name)
        for assignment in b_assignments:
            assignment.reassign(entity_a.name)

        for skip in self.skips:
            if skip.week_label != week_text:
                continue
            owner_key = skip.housemate_name.casefold()
            chore_key = skip.chore_name.casefold()
            if owner_key == a_key and chore_key in a_chore_keys:
                skip.reassign(entity_b.name)
            elif owner_key == b_key and chore_key in b_chore_keys:
                skip.reassign(entity_a.name)

        swap = SwapRecord.create(week_text, entity_a.name, entity_b.name)
        self.swaps.append(swap)
        return self.assignments_for(week_text)

    def validate_swap(self, housemate_a, housemate_b, week_label):
        clean_a = _clean_name(housemate_a, "housemate")
        clean_b = _clean_name(housemate_b, "housemate")
        if clean_a.casefold() == clean_b.casefold():
            raise FlatShareError("swap requires two distinct housemates")

        entity_a = self._find_housemate(clean_a)
        if entity_a is None:
            raise FlatShareError("unknown housemate: %s" % clean_a)
        if not entity_a.active:
            raise FlatShareError("housemate is not active: %s" % entity_a.name)

        entity_b = self._find_housemate(clean_b)
        if entity_b is None:
            raise FlatShareError("unknown housemate: %s" % clean_b)
        if not entity_b.active:
            raise FlatShareError("housemate is not active: %s" % entity_b.name)

        week_text = WeekLabel.parse(_week_text(week_label)).as_string()
        week_assignments = self.assignments_for(week_text)
        if not week_assignments:
            raise FlatShareError("no assignments for week: %s" % week_text)

        a_key = entity_a.name.casefold()
        b_key = entity_b.name.casefold()
        a_assignments = [
            assignment
            for assignment in week_assignments
            if assignment.housemate_name.casefold() == a_key
        ]
        b_assignments = [
            assignment
            for assignment in week_assignments
            if assignment.housemate_name.casefold() == b_key
        ]
        if not a_assignments:
            raise FlatShareError(
                "housemate has no assignment in %s: %s"
                % (week_text, entity_a.name)
            )
        if not b_assignments:
            raise FlatShareError(
                "housemate has no assignment in %s: %s"
                % (week_text, entity_b.name)
            )

        if self.swap_for_housemate(week_text, entity_a.name) is not None:
            raise FlatShareError(
                "housemate already participated in a swap in %s: %s"
                % (week_text, entity_a.name)
            )
        if self.swap_for_housemate(week_text, entity_b.name) is not None:
            raise FlatShareError(
                "housemate already participated in a swap in %s: %s"
                % (week_text, entity_b.name)
            )

        a_chore_keys = {
            assignment.chore_name.casefold() for assignment in a_assignments
        }
        b_chore_keys = {
            assignment.chore_name.casefold() for assignment in b_assignments
        }
        moving_skips = []
        for skip in self.skips:
            if skip.week_label != week_text:
                continue
            owner_key = skip.housemate_name.casefold()
            chore_key = skip.chore_name.casefold()
            if owner_key == a_key and chore_key in a_chore_keys:
                moving_skips.append((skip, entity_b.name))
            elif owner_key == b_key and chore_key in b_chore_keys:
                moving_skips.append((skip, entity_a.name))

        self._validate_skip_moves(week_text, moving_skips)

    def swap_for_housemate(self, week_label, housemate_name):
        week_text = WeekLabel.parse(_week_text(week_label)).as_string()
        key = _clean_name(housemate_name, "housemate").casefold()
        for swap in self.swaps:
            if swap.week_label != week_text:
                continue
            if swap.housemate_a.casefold() == key:
                return swap
            if swap.housemate_b.casefold() == key:
                return swap
        return None

    def active_housemates(self):
        return sorted(
            [housemate for housemate in self.housemates if housemate.active],
            key=lambda item: _name_key(item.name),
        )

    def active_chores(self):
        return sorted(
            [chore for chore in self.chores if chore.active],
            key=lambda item: _name_key(item.name),
        )

    def history_for_active_set(self):
        return [
            assignment
            for assignment in self.assignments
            if assignment.active_set_version == self.active_set_version
        ]

    def bump_active_set_version(self):
        self.active_set_version += 1
        return self.active_set_version

    def _find_housemate(self, name):
        key = name.casefold()
        for housemate in self.housemates:
            if housemate.name.casefold() == key:
                return housemate
        return None

    def _find_chore(self, name):
        key = name.casefold()
        for chore in self.chores:
            if chore.name.casefold() == key:
                return chore
        return None

    def _validate_skip_moves(self, week_text, moving_skips):
        moving_ids = {id(skip) for skip, _ in moving_skips}
        occupied = set()
        for skip in self.skips:
            if skip.week_label != week_text:
                continue
            if id(skip) in moving_ids:
                continue
            occupied.add(
                (
                    skip.housemate_name.casefold(),
                    skip.chore_name.casefold(),
                )
            )

        for skip, new_owner in moving_skips:
            key = (new_owner.casefold(), skip.chore_name.casefold())
            if key in occupied:
                raise FlatShareError(
                    "swap would create duplicate skip for %s / %s in %s"
                    % (new_owner, skip.chore_name, week_text)
                )
            occupied.add(key)


def _clean_name(value, kind):
    if not isinstance(value, str):
        raise FlatShareError("%s name must be text" % kind)
    name = value.strip()
    if not name:
        raise FlatShareError("%s name must not be empty" % kind)
    return name


def _name_key(name):
    return (name.casefold(), name)


def _week_text(value):
    if hasattr(value, "as_string"):
        return value.as_string()
    return str(value)
