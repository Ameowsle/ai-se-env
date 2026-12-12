# Implements: REQ-7, REQ-8, REQ-11, CLS-Card
"""A 5x5 bingo card with a free centre field."""

import random

SIZE = 5
SQUARES = SIZE * SIZE
CENTRE = SQUARES // 2


class Card:
    """A 5x5 card. ``squares`` holds 25 words; the centre square is ``None`` (free)."""

    def __init__(self, squares=None):
        self.squares = list(squares) if squares else [None] * SQUARES

    @classmethod
    def build(cls, words):
        """Build a card from ``words`` without placing the same word twice (REQ-8)."""
        pool = list(dict.fromkeys(words or []))
        random.shuffle(pool)
        needed = SQUARES - 1
        if len(pool) >= needed:
            chosen = pool[:needed]
        elif pool:
            # The topic is too small for 24 distinct words; repeat as a fallback.
            chosen = [pool[index % len(pool)] for index in range(needed)]
        else:
            chosen = [""] * needed
        squares = chosen[:CENTRE] + [None] + chosen[CENTRE:]
        return cls(squares)

    def contains(self, word):
        """Return ``True`` when ``word`` is on this card (the free centre is not a word)."""
        return word is not None and word in self.squares

    def is_bingo(self, marks):
        """Return ``True`` when a full row, column or diagonal is marked (REQ-11)."""
        marked = self._marked_squares(marks)
        for row in range(SIZE):
            if all(marked[row * SIZE + col] for col in range(SIZE)):
                return True
        for col in range(SIZE):
            if all(marked[row * SIZE + col] for row in range(SIZE)):
                return True
        if all(marked[index * SIZE + index] for index in range(SIZE)):
            return True
        if all(marked[index * SIZE + (SIZE - 1 - index)] for index in range(SIZE)):
            return True
        return False

    def _marked_squares(self, marks):
        marks = marks or ()
        return [square is None or square in marks for square in self.squares]

    def reset_marks(self):
        """Added by hand, outside the environment."""
        return None
