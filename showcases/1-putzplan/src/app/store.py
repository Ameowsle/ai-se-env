# Implements: REQ-7, REQ-8, REQ-26, REQ-28, REQ-29, REQ-30, REQ-37, CLS-StateStore
import json
import os
import tempfile

from .errors import FlatShareError
from .models import Assignment, Chore, Housemate, SkipRecord, SwapRecord
from .state import FlatShareState


class StateStore:
    def load(self, path):
        filename = os.path.abspath(os.fspath(path))
        if not os.path.exists(filename):
            state = FlatShareState()
            self.save(filename, state)
            return state

        try:
            with open(filename, "r", encoding="utf-8") as handle:
                text = handle.read()
        except OSError as exc:
            raise FlatShareError("cannot read data file %s: %s" % (filename, exc))

        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise FlatShareError("invalid JSON in data file %s: %s" % (filename, exc))

        return _state_from_dict(data, filename)

    def save(self, path, state):
        filename = os.path.abspath(os.fspath(path))
        directory = os.path.dirname(filename)
        if not os.path.isdir(directory):
            raise FlatShareError(
                "cannot write data file %s: directory does not exist" % filename
            )

        data = _state_to_dict(state)
        fd = None
        temp_path = None
        try:
            fd, temp_path = tempfile.mkstemp(
                prefix=".flatshare-",
                suffix=".tmp",
                dir=directory,
                text=True,
            )
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                fd = None
                json.dump(data, handle, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, filename)
            temp_path = None
        except (OSError, TypeError, ValueError) as exc:
            raise FlatShareError("cannot write data file %s: %s" % (filename, exc))
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            if temp_path is not None:
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass


def _state_to_dict(state):
    return {
        "active_set_version": int(state.active_set_version),
        "housemates": [
            {"name": housemate.name, "active": bool(housemate.active)}
            for housemate in state.housemates
        ],
        "chores": [
            {"name": chore.name, "active": bool(chore.active)}
            for chore in state.chores
        ],
        "assignments": [
            {
                "week_label": assignment.week_label,
                "housemate_name": assignment.housemate_name,
                "chore_name": assignment.chore_name,
                "active_set_version": int(assignment.active_set_version),
            }
            for assignment in state.assignments
        ],
        "skips": [
            {
                "week_label": skip.week_label,
                "housemate_name": skip.housemate_name,
                "chore_name": skip.chore_name,
            }
            for skip in state.skips
        ],
        "swaps": [
            {
                "week_label": swap.week_label,
                "housemate_a": swap.housemate_a,
                "housemate_b": swap.housemate_b,
            }
            for swap in state.swaps
        ],
    }


def _state_from_dict(data, filename):
    if not isinstance(data, dict):
        raise FlatShareError(
            "invalid data file %s: top-level value must be an object" % filename
        )

    version = _as_int(
        data.get("active_set_version", 0), "active_set_version", filename
    )

    housemates = []
    raw_housemates = data.get("housemates", [])
    if raw_housemates is None:
        raw_housemates = []
    if not isinstance(raw_housemates, list):
        raise FlatShareError(
            "invalid data file %s: housemates must be a list" % filename
        )
    for index, item in enumerate(raw_housemates):
        if isinstance(item, str):
            housemates.append(Housemate(item, True))
            continue
        if not isinstance(item, dict):
            raise FlatShareError(
                "invalid data file %s: housemates[%d] must be an object"
                % (filename, index)
            )
        name = _as_str(
            item.get("name"), "housemates[%d].name" % index, filename
        )
        housemates.append(Housemate(name, bool(item.get("active", True))))

    chores = []
    raw_chores = data.get("chores", [])
    if raw_chores is None:
        raw_chores = []
    if not isinstance(raw_chores, list):
        raise FlatShareError(
            "invalid data file %s: chores must be a list" % filename
        )
    for index, item in enumerate(raw_chores):
        if isinstance(item, str):
            chores.append(Chore(item, True))
            continue
        if not isinstance(item, dict):
            raise FlatShareError(
                "invalid data file %s: chores[%d] must be an object"
                % (filename, index)
            )
        name = _as_str(item.get("name"), "chores[%d].name" % index, filename)
        chores.append(Chore(name, bool(item.get("active", True))))

    assignments = []
    raw_assignments = data.get("assignments", [])
    if raw_assignments is None:
        raw_assignments = []
    if not isinstance(raw_assignments, list):
        raise FlatShareError(
            "invalid data file %s: assignments must be a list" % filename
        )
    for index, item in enumerate(raw_assignments):
        if not isinstance(item, dict):
            raise FlatShareError(
                "invalid data file %s: assignments[%d] must be an object"
                % (filename, index)
            )
        week_label = _as_str(
            item.get("week_label"), "assignments[%d].week_label" % index, filename
        )
        housemate_name = _as_str(
            item.get("housemate_name"),
            "assignments[%d].housemate_name" % index,
            filename,
        )
        chore_name = _as_str(
            item.get("chore_name"),
            "assignments[%d].chore_name" % index,
            filename,
        )
        assignment_version = _as_int(
            item.get("active_set_version", version),
            "assignments[%d].active_set_version" % index,
            filename,
        )
        assignments.append(
            Assignment(
                week_label,
                housemate_name,
                chore_name,
                assignment_version,
            )
        )

    if "skips" in data:
        raw_skips = data.get("skips")
    else:
        raw_skips = data.get("skip_records", [])
    if raw_skips is None:
        raw_skips = []
    if not isinstance(raw_skips, list):
        raise FlatShareError(
            "invalid data file %s: skips must be a list" % filename
        )

    skips = []
    for index, item in enumerate(raw_skips):
        if not isinstance(item, dict):
            raise FlatShareError(
                "invalid data file %s: skips[%d] must be an object"
                % (filename, index)
            )
        week_label = _as_str(
            item.get("week_label"), "skips[%d].week_label" % index, filename
        )
        housemate_name = _as_str(
            item.get("housemate_name"),
            "skips[%d].housemate_name" % index,
            filename,
        )
        chore_name = _as_str(
            item.get("chore_name"), "skips[%d].chore_name" % index, filename
        )
        skips.append(SkipRecord(week_label, housemate_name, chore_name))

    raw_swaps = data.get("swaps", [])
    if raw_swaps is None:
        raw_swaps = []
    if not isinstance(raw_swaps, list):
        raise FlatShareError(
            "invalid data file %s: swaps must be a list" % filename
        )

    swaps = []
    for index, item in enumerate(raw_swaps):
        if not isinstance(item, dict):
            raise FlatShareError(
                "invalid data file %s: swaps[%d] must be an object"
                % (filename, index)
            )
        week_label = _as_str(
            item.get("week_label"), "swaps[%d].week_label" % index, filename
        )
        housemate_a = _as_str(
            item.get("housemate_a"),
            "swaps[%d].housemate_a" % index,
            filename,
        )
        housemate_b = _as_str(
            item.get("housemate_b"),
            "swaps[%d].housemate_b" % index,
            filename,
        )
        swaps.append(SwapRecord.create(week_label, housemate_a, housemate_b))

    return FlatShareState(
        active_set_version=version,
        housemates=housemates,
        chores=chores,
        assignments=assignments,
        skips=skips,
        swaps=swaps,
    )


def _as_int(value, label, filename):
    if isinstance(value, bool):
        raise FlatShareError(
            "invalid data file %s: %s must be an integer" % (filename, label)
        )
    try:
        return int(value)
    except (TypeError, ValueError):
        raise FlatShareError(
            "invalid data file %s: %s must be an integer" % (filename, label)
        )


def _as_str(value, label, filename):
    if not isinstance(value, str):
        raise FlatShareError(
            "invalid data file %s: %s must be text" % (filename, label)
        )
    return value
