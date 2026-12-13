# Implements: REQ-5, REQ-6, REQ-14, REQ-16, REQ-18, REQ-28, CLS-AssignmentPlanner
"""Fair rotation: fewest prior assignments, then oldest last assignment, then name."""

from .assignment import STATUS_ASSIGNED, Assignment
from .timeutil import current_iso_week, now_timestamp


class AssignmentPlanner:
    def plan_week(self, state):
        """Return one :class:`Assignment` per chore for the current ISO week."""
        iso_week = current_iso_week()
        assignments = []
        for chore in state.chores:
            housemate = self.select_housemate(state, chore)
            if housemate is None:
                continue
            assignments.append(
                Assignment(
                    iso_week=iso_week,
                    chore_name=chore.name,
                    housemate_name=housemate.name,
                    status=STATUS_ASSIGNED,
                    assigned_at=now_timestamp(),
                )
            )
        return assignments

    def select_housemate(self, state, chore):
        """Pick the active housemate for ``chore``; ``None`` when nobody is active."""
        candidates = state.active_housemates()
        if not candidates:
            return None

        def fairness_key(housemate):
            return (
                state.assignment_count(housemate.name, chore.name),
                state.last_assignment_time(housemate.name, chore.name),
                housemate.name.lower(),
            )

        return min(candidates, key=fairness_key)
