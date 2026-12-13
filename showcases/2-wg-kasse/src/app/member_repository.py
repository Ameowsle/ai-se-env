# Implements: REQ-5, REQ-11, REQ-13, CLS-MemberRepository
"""Persistence for flat-share members."""

DEFAULT_MEMBER_NAMES = ("Anna", "Ben", "Chiara", "David", "Elena")


class MemberRepository:
    def __init__(self, db):
        self.db = db

    def list_members(self):
        return self.db.query("SELECT id, name FROM members ORDER BY name")

    def get_member(self, member_id):
        rows = self.db.query("SELECT id, name FROM members WHERE id = ?", (member_id,))
        return rows[0] if rows else None

    def get_members(self, member_ids):
        """Return only the members whose ids exist, deduplicated and ordered by name."""
        wanted = []
        for member_id in member_ids or []:
            if member_id not in wanted:
                wanted.append(member_id)
        if not wanted:
            return []
        placeholders = ", ".join("?" for _ in wanted)
        return self.db.query(
            "SELECT id, name FROM members WHERE id IN (" + placeholders + ") ORDER BY name",
            tuple(wanted),
        )

    def seed_members(self):
        existing = self.list_members()
        if existing:
            return existing
        for name in DEFAULT_MEMBER_NAMES:
            self.db.execute("INSERT INTO members (name) VALUES (?)", (name,))
        return self.list_members()
