# Implements: REQ-2, REQ-5, REQ-8, REQ-9, REQ-10, REQ-13, REQ-15, REQ-16, REQ-22, REQ-23, REQ-24, REQ-27
try:
    from .bingo_card import BingoCard
    from .game_player import GamePlayer
    from .leaderboard import Leaderboard
    from .errors import GameError, UnauthorizedError
except ImportError:  # pragma: no cover - supports direct script execution
    from bingo_card import BingoCard
    from game_player import GamePlayer
    from leaderboard import Leaderboard
    from errors import GameError, UnauthorizedError


class Game:
    def __init__(self):
        self.join_code = None
        self.host_token = None
        self.topic = None
        self.words = []
        self.closed = False
        self._leaderboard = Leaderboard()
        self._players = {}

    def initialize(self, join_code, host_token, topic, words):
        distinct_words = self._distinct_words(words)
        if len(distinct_words) < 24:
            raise GameError("a game needs at least 24 distinct words")

        self.join_code = join_code
        self.host_token = host_token
        self.topic = topic
        self.words = distinct_words
        self.closed = False
        self._leaderboard = Leaderboard()
        self._players = {}
        return self

    def add_player(self, nickname):
        if self.closed:
            raise GameError("this game is closed")

        nickname = self._clean_nickname(nickname)
        key = nickname.casefold()
        if key in self._players:
            raise GameError("nickname is already used in this game")
        if len(self._players) >= 200:
            raise GameError("this game is full (200 players maximum)")

        card = BingoCard.create(self.words)
        player = GamePlayer(nickname, card)
        self._players[key] = player
        self._leaderboard.update(self._players.values())
        return card

    def mark_word(self, nickname, word, marked, now):
        player = self._get_player(nickname)

        if not isinstance(word, str):
            raise GameError("word must be a non-empty string")
        word = word.strip()
        if not word:
            raise GameError("word must be a non-empty string")
        if not player.card.contains(word):
            raise GameError("word is not on this player's card")

        if marked:
            player.card.mark(word)
        else:
            player.card.unmark(word)

        new_bingos = player.card.evaluate_bingos(now)
        if new_bingos:
            player.record_bingos(new_bingos)
            self._leaderboard.update(self._players.values())

        return {
            "card": player.card.to_dict(),
            "new_bingos": [self._bingo_dict(bingo) for bingo in new_bingos],
            "bingo_count": player.bingo_count(),
            "leaderboard": [entry._to_dict() for entry in self._leaderboard.entries()],
        }

    def get_card(self, nickname):
        return self._get_player(nickname).card.to_dict()

    def leaderboard(self):
        return self._leaderboard.entries()

    def snapshot(self):
        return {
            "join_code": self.join_code,
            "topic": self.topic,
            "closed": self.closed,
            "player_count": len(self._players),
            "leaderboard": [entry._to_dict() for entry in self._leaderboard.entries()],
        }

    def close(self, host_token):
        if host_token != self.host_token:
            raise UnauthorizedError("invalid host token")
        self.closed = True
        return {"join_code": self.join_code, "closed": True}

    def _clean_nickname(self, nickname):
        if not isinstance(nickname, str):
            nickname = ""
        nickname = nickname.strip()
        if not nickname:
            raise GameError("nickname must not be empty")
        return nickname

    def _get_player(self, nickname):
        if not isinstance(nickname, str):
            nickname = ""
        key = nickname.strip().casefold()
        if not key or key not in self._players:
            raise GameError("player is not in this game")
        return self._players[key]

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

    def _bingo_dict(self, bingo):
        return {
            "line_type": bingo.line_type,
            "line_index": bingo.line_index,
            "completed_at": bingo.completed_at,
        }
