# Implements: REQ-10, REQ-11, REQ-12, REQ-13, REQ-14, REQ-15, REQ-27
import random

try:
    from .errors import GameError
except ImportError:  # pragma: no cover - supports direct script execution
    from errors import GameError


class Bingo:
    def __init__(self, line_type, line_index, completed_at):
        self.line_type = line_type
        self.line_index = line_index
        self.completed_at = completed_at

    def reset_marks(self):
        """Added by hand, outside the environment."""
        return None


class BingoCard:
    SIZE = 5
    CENTER = 12

    def __init__(self):
        self._grid = [""] * 25
        self._marked = set()
        self._bingos = []
        self._completed_lines = set()

    @classmethod
    def create(cls, words):
        unique = []
        seen = set()
        for word in words or []:
            if not isinstance(word, str):
                continue
            word = word.strip()
            if not word:
                continue
            key = word.casefold()
            if key in seen:
                continue
            seen.add(key)
            unique.append(word)

        if len(unique) < 24:
            raise GameError("a bingo card needs at least 24 distinct words")

        chosen = random.sample(unique, 24)
        random.shuffle(chosen)

        card = cls()
        card._grid[cls.CENTER] = "FREE"
        card._marked.add(cls.CENTER)

        positions = [index for index in range(card.SIZE * card.SIZE) if index != cls.CENTER]
        for position, word in zip(positions, chosen):
            card._grid[position] = word
        return card

    def mark(self, word):
        index = self._index_of(word)
        if index is None:
            return False
        self._marked.add(index)
        return True

    def unmark(self, word):
        index = self._index_of(word)
        if index is None:
            return False
        self._marked.discard(index)
        return True

    def evaluate_bingos(self, now):
        new_bingos = []
        for line_type, line_index, indices in self._all_lines():
            key = (line_type, line_index)
            if key in self._completed_lines:
                continue
            if all(index in self._marked for index in indices):
                bingo = Bingo(line_type, line_index, now)
                self._bingos.append(bingo)
                self._completed_lines.add(key)
                new_bingos.append(bingo)
        return new_bingos

    def contains(self, word):
        return self._index_of(word) is not None

    def to_dict(self):
        cells = []
        row = []
        board = []
        for index, word in enumerate(self._grid):
            display = "FREE" if index == self.CENTER else word
            cell = {
                "word": display,
                "marked": index in self._marked,
                "free": index == self.CENTER,
            }
            cells.append(cell)
            row.append(display)
            if len(row) == self.SIZE:
                board.append(row)
                row = []

        marked_words = [
            self._grid[index]
            for index in sorted(self._marked)
            if index != self.CENTER and isinstance(self._grid[index], str)
        ]

        return {
            "size": self.SIZE,
            "cells": cells,
            "grid": list(self._grid),
            "board": board,
            "words": [
                self._grid[index]
                for index in range(len(self._grid))
                if index != self.CENTER
            ],
            "marked": marked_words,
            "marked_indices": sorted(self._marked),
            "free_center": True,
            "bingo_count": len(self._bingos),
            "bingos": [
                {
                    "line_type": bingo.line_type,
                    "line_index": bingo.line_index,
                    "completed_at": bingo.completed_at,
                }
                for bingo in self._bingos
            ],
        }

    def _index_of(self, word):
        if not isinstance(word, str):
            return None
        target = word.strip()
        if not target:
            return None

        for index, existing in enumerate(self._grid):
            if index == self.CENTER:
                continue
            if existing == target:
                return index

        folded = target.casefold()
        for index, existing in enumerate(self._grid):
            if index == self.CENTER or not isinstance(existing, str):
                continue
            if existing.casefold() == folded:
                return index
        return None

    def _all_lines(self):
        lines = []
        for row in range(self.SIZE):
            lines.append(("row", row, [row * self.SIZE + col for col in range(self.SIZE)]))
        for col in range(self.SIZE):
            lines.append(("column", col, [row * self.SIZE + col for row in range(self.SIZE)]))
        lines.append(("diagonal", 0, [0, 6, 12, 18, 24]))
        lines.append(("diagonal", 1, [4, 8, 12, 16, 20]))
        return lines
