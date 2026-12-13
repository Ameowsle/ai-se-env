# Implements: REQ-5, REQ-7, REQ-8, REQ-9, REQ-11, REQ-17, REQ-27, CLS-Assignment
'''One recorded assignment of a chore to a housemate in an ISO week.'''

STATUS_ASSIGNED = 'assigned'
STATUS_DONE = 'done'
STATUS_SKIPPED = 'skipped'


class Assignment:
    def __init__(
        self,
        iso_week,
        chore_name,
        housemate_name,
        status=STATUS_ASSIGNED,
        assigned_at=None,
        completed_at=None,
        skipped_at=None,
    ):
        self.iso_week = iso_week
        self.chore_name = chore_name
        self.housemate_name = housemate_name
        self.status = status
        self.assigned_at = assigned_at
        self.completed_at = completed_at
        self.skipped_at = skipped_at

    def set_housemate(self, housemate):
        name = getattr(housemate, 'name', housemate)
        self.housemate_name = str(name)
        return self.housemate_name

    def to_dict(self):
        return {
            'iso_week': self.iso_week,
            'chore': self.chore_name,
            'housemate': self.housemate_name,
            'status': self.status,
            'assigned_at': self.assigned_at,
            'completed_at': self.completed_at,
            'skipped_at': self.skipped_at,
        }

    @classmethod
    def from_dict(cls, data):
        payload = data if isinstance(data, dict) else {}
        return cls(
            iso_week=str(payload.get('iso_week', '')),
            chore_name=str(payload.get('chore', '')),
            housemate_name=str(payload.get('housemate', '')),
            status=str(payload.get('status', STATUS_ASSIGNED)),
            assigned_at=payload.get('assigned_at'),
            completed_at=payload.get('completed_at'),
            skipped_at=payload.get('skipped_at'),
        )
