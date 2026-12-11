# Implements: REQ-5, REQ-6, REQ-20, CLS-WordListService
"""Serves topics and their word lists as JSON read from JSON files (no API key)."""

import json
from pathlib import Path

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "wordlists"


class WordListService:
    """Reads one JSON file per topic: ``{"id": ..., "name": ..., "words": [...]}``."""

    def __init__(self, data_dir=None):
        self.data_dir = Path(data_dir) if data_dir else DEFAULT_DATA_DIR

    def get_topics(self):
        """Return the available topics as JSON-ready dicts (REQ-6)."""
        topics = []
        for path in sorted(self.data_dir.glob("*.json")):
            data = self._load(path)
            if data is None:
                continue
            topic_id = str(data.get("id") or path.stem)
            topics.append({
                "id": topic_id,
                "name": str(data.get("name") or topic_id.replace("-", " ").title()),
                "word_count": len(data.get("words") or []),
            })
        topics.sort(key=lambda topic: topic["name"].lower())
        return topics

    def get_words(self, topic_id):
        """Return the word list of ``topic_id``; raise ``ValueError`` when unknown (REQ-5)."""
        wanted = (topic_id or "").strip()
        if not wanted:
            raise ValueError("Please choose a topic.")
        for path in sorted(self.data_dir.glob("*.json")):
            data = self._load(path)
            if data is None:
                continue
            current = str(data.get("id") or path.stem)
            if current == wanted:
                words = [str(word) for word in (data.get("words") or [])]
                if not words:
                    raise ValueError("The topic '%s' has no words." % wanted)
                return words
        raise ValueError(
            "Unknown topic '%s'. Available topics: %s"
            % (wanted, ", ".join(topic["id"] for topic in self.get_topics()) or "none")
        )

    @staticmethod
    def _load(path):
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None
