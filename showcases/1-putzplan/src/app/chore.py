# Implements: REQ-3, REQ-4, REQ-5, REQ-11, CLS-Chore
"""A chore record."""


class Chore:
    def __init__(self, name):
        self.name = name

    def to_dict(self):
        return {"name": self.name}

    @classmethod
    def from_dict(cls, data):
        payload = data if isinstance(data, dict) else {}
        return cls(str(payload.get("name", "")))
