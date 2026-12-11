# Implements: REQ-1, REQ-2, REQ-5, REQ-7, REQ-8, REQ-9, REQ-12, REQ-13, REQ-14, REQ-17, REQ-18, REQ-19, REQ-22, REQ-23, REQ-24, REQ-25, REQ-26, REQ-27, REQ-28
import threading
import time

try:
    from .game import Game
    from .word_list_client import WordListClient
    from .generators import JoinCodeGenerator, HostTokenGenerator
    from .errors import GameError, WordListError, NotFoundError
except ImportError:  # pragma: no cover - supports direct script execution
    from game import Game
    from word_list_client import WordListClient
    from generators import JoinCodeGenerator, HostTokenGenerator
    from errors import GameError, WordListError, NotFoundError


class GameService:
    def __init__(
        self,
        word_list_client=None,
        join_code_generator=None,
        host_token_generator=None,
    ):
        self.word_list_client = word_list_client or WordListClient()
        self.join_code_generator = join_code_generator or JoinCodeGenerator()
        self.host_token_generator = host_token_generator or HostTokenGenerator()
        self._games = {}
        self._lock = threading.RLock()

    def get_topics(self):
        with self._lock:
            return self.word_list_client.get_topics()

    def create_game(self, topic):
        with self._lock:
            if not isinstance(topic, str) or not topic.strip():
                raise GameError("topic is required")
            topic = topic.strip()

            try:
                words = self.word_list_client.fetch_words(topic)
            except GameError:
                raise
            except Exception as exc:
                raise WordListError(str(exc)) from exc

            distinct_words = self._distinct_words(words)
            if len(distinct_words) < 24:
                raise WordListError(
                    f"word list for topic '{topic}' must contain at least 24 distinct words"
                )

            join_code = self.join_code_generator.generate(set(self._games.keys()))
            host_token = self.host_token_generator.generate()

            game = Game()
            game.initialize(join_code, host_token, topic, distinct_words)
            self._games[join_code.upper()] = game

            return {
                "join_code": join_code,
                "host_token": host_token,
                "topic": topic,
            }

    def join_game(self, join_code, nickname):
        with self._lock:
            game = self._get_game(join_code)
            cleaned_nickname = nickname.strip() if isinstance(nickname, str) else ""
            card = game.add_player(cleaned_nickname)
            return {
                "nickname": cleaned_nickname,
                "card": card.to_dict(),
                "player_count": game.snapshot()["player_count"],
            }

    def get_card(self, join_code, nickname):
        with self._lock:
            return self._get_game(join_code).get_card(nickname)

    def mark_word(self, join_code, nickname, word, marked):
        with self._lock:
            game = self._get_game(join_code)
            return game.mark_word(nickname, word, marked, time.time())

    def get_leaderboard(self, join_code):
        with self._lock:
            entries = self._get_game(join_code).leaderboard()
            return [entry._to_dict() for entry in entries]

    def get_game_state(self, join_code):
        with self._lock:
            return self._get_game(join_code).snapshot()

    def close_game(self, join_code, host_token):
        with self._lock:
            return self._get_game(join_code).close(host_token)

    def _get_game(self, join_code):
        code = join_code.strip().upper() if isinstance(join_code, str) else ""
        if not code or code not in self._games:
            raise NotFoundError(f"unknown join code '{join_code}'")
        return self._games[code]

    def _distinct_words(self, words):
        result = []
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
            result.append(word)
        return result
