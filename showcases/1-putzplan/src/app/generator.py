# Implements: REQ-9, REQ-10, REQ-12, REQ-13, REQ-14, REQ-16, REQ-33, REQ-34, REQ-40, CLS-AssignmentGenerator
from .errors import FlatShareError
from .models import Assignment


class AssignmentGenerator:
    def generate(self, active_housemates, active_chores, history, week_label, active_set_version):
        housemates = sorted(active_housemates, key=lambda item: _name_key(_entity_name(item)))
        chores = sorted(active_chores, key=lambda item: _name_key(_entity_name(item)))
        if not housemates or not chores:
            raise FlatShareError("cannot generate assignments without active housemates and chores")

        previous = []
        if history:
            for assignment in history:
                if assignment.active_set_version == active_set_version:
                    previous.append(assignment)

        latest_by_chore = _latest_assignments_by_chore(previous)
        result = []
        for index, chore in enumerate(chores):
            chore_name = _entity_name(chore)
            latest = latest_by_chore.get(chore_name.casefold())
            if latest is None:
                owner_index = index % len(housemates)
            else:
                owner_index = _index_of_name(housemates, latest.housemate_name)
                if owner_index is None:
                    owner_index = index % len(housemates)
                else:
                    owner_index = (owner_index + 1) % len(housemates)

            result.append(
                Assignment(
                    week_label,
                    _entity_name(housemates[owner_index]),
                    chore_name,
                    active_set_version,
                )
            )
        return result


def _latest_assignments_by_chore(assignments):
    latest = {}
    for assignment in assignments:
        key = assignment.chore_name.casefold()
        current = latest.get(key)
        if current is None or _week_key(assignment.week_label) >= _week_key(current.week_label):
            latest[key] = assignment
    return latest


def _week_key(label):
    return "" if label is None else str(label)


def _index_of_name(entities, name):
    key = name.casefold()
    for index, entity in enumerate(entities):
        if _entity_name(entity).casefold() == key:
            return index
    return None


def _entity_name(entity):
    if hasattr(entity, "name"):
        return entity.name
    return str(entity)


def _name_key(name):
    return (name.casefold(), name)
