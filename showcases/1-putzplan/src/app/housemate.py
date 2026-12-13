# Implements: REQ-1, REQ-2, REQ-10, REQ-24, REQ-26, CLS-Housemate
"""A housemate record (active or soft-deleted)."""


class Housemate:
    def __init__(self, name, removed_at=None):
        self.name = name
        self.removed_at = removed_at

    def is_active(self):
        return self.removed_at is None

    def mark_removed(self, timestamp):
        self.removed_at = timestamp
        return self.removed_at

    def reactivate(self):
        self.removed_at = None
        return self.removed_at

    def to_dict(self):
        return {"name": self.name, "removed_at": self.removed_at}

    @classmethod
    def from_dict(cls, data):
        payload = data if isinstance(data, dict) else {}
        return cls(name=str(payload.get("name", "")), removed_at=payload.get("removed_at"))
