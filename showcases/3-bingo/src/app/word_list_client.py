# Implements: REQ-4, REQ-5, REQ-6, REQ-25
import json
import os
import re
import urllib.parse
import urllib.request

try:
    from .errors import WordListError
except ImportError:  # pragma: no cover - supports direct script execution
    from errors import WordListError


class WordListClient:
    def __init__(self, base_url="http://127.0.0.1:8001", timeout=2.0, word_lists_dir=None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._word_lists_dir = word_lists_dir or os.path.join(
            os.path.dirname(__file__), "word_lists"
        )

    def get_topics(self):
        try:
            data = self._get_json("/topics")
        except Exception:
            return self._local_topics()

        topics = data.get("topics", []) if isinstance(data, dict) else data
        if not isinstance(topics, list):
            raise WordListError("word-list service returned an invalid topic list")
        return [str(topic) for topic in topics]

    def fetch_words(self, topic):
        path = "/topics/" + urllib.parse.quote(str(topic), safe="") + "/words"
        try:
            data = self._get_json(path)
        except Exception:
            return self._local_words(topic)

        words = data.get("words", []) if isinstance(data, dict) else data
        if not isinstance(words, list):
            raise WordListError("word-list service returned an invalid word list")
        return [str(word) for word in words]

    def _get_json(self, path):
        request = urllib.request.Request(
            self.base_url + path,
            headers={"Accept": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            payload = response.read().decode("utf-8")
        return json.loads(payload)

    def _local_topics(self):
        if not os.path.isdir(self._word_lists_dir):
            return []
        return sorted(
            os.path.splitext(filename)[0]
            for filename in os.listdir(self._word_lists_dir)
            if filename.endswith(".json")
        )

    def _local_words(self, topic):
        safe_topic = re.sub(r"[^A-Za-z0-9_.-]", "", str(topic))
        if not safe_topic:
            raise WordListError("word-list topic is invalid")

        path = os.path.join(self._word_lists_dir, safe_topic + ".json")
        if not os.path.isfile(path):
            raise WordListError(f"word list for topic '{topic}' is unavailable")

        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)

        if isinstance(data, dict):
            words = data.get("words", [])
        else:
            words = data

        if not isinstance(words, list):
            raise WordListError(f"word list for topic '{topic}' is invalid")
        return [str(word) for word in words]
