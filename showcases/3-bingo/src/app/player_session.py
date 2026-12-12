# Implements: REQ-9, REQ-10, REQ-16, REQ-24, REQ-25, CLS-PlayerSession
"""The server-side state of one player in one game."""

from .card import Card


class PlayerSession:
    """Nickname, card and marks of a single player.

    Marks have set semantics: ``mark`` only ever adds a word to the mark set,
    so marking the same word twice keeps the mark and returns the unchanged
    marks (REQ-10). A mark is removed only by the explicit ``unmark`` action
    (REQ-25); nothing else ever clears marks.
    """

    def __init__(self, nickname, card=None):
        self.nickname = nickname
        self.card = card if card is not None else Card()
        self.marks = set()

    @classmethod
    def create(cls, nickname, words):
        return cls(nickname, Card.build(words))

    def mark(self, word):
        """Mark ``word``; return ``False`` when it is not on the card (REQ-10).

        Idempotent by construction: this is a pure set-add, so marking a word
        that is already marked keeps the mark set, returns ``True`` without an
        error and never toggles the mark off (a bingo cannot be lost by
        tapping the same square twice).
        """
        if not self.card.contains(word):
            return False
        self.marks.add(word)
        return True

    def unmark(self, word):
        """Remove a mark again; only this explicit action clears a mark (REQ-25)."""
        self.marks.discard(word)
        return self.marks

    def snapshot(self):
        """Card and own marks as JSON-ready data (REQ-16)."""
        return {
            "nickname": self.nickname,
            "card": list(self.card.squares),
            "marks": sorted(self.marks),
        }
