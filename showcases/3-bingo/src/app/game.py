# Implements: REQ-2, REQ-4, REQ-12, REQ-14, REQ-19, CLS-Game
"""One game (one lecture round) with its players, winner and leaderboard."""

import hmac

from .player_session import PlayerSession

STATUS_RUNNING = "running"
STATUS_FINISHED = "finished"
STATUS_CLOSED = "closed"


class Game:
    """In-memory game state for one join code."""

    def __init__(self, join_code, topic_id, host_token, words=None):
        self.join_code = join_code
        self.topic_id = topic_id
        self.host_token = host_token
        self.words = list(words or [])
        self.status = STATUS_RUNNING
        self.winner_nickname = None
        self.leaderboard = []
        self.players = {}

    @classmethod
    def create(cls, join_code, topic_id, host_token, words):
        return cls(join_code, topic_id, host_token, words)

    def add_player(self, nickname, words):
        """Create a new player session with a fresh card (REQ-7)."""
        session = PlayerSession.create(nickname, words)
        self.players[self._player_key(nickname)] = session
        return session

    def find_player(self, nickname):
        """Return the existing session for ``nickname`` or ``None`` (REQ-24)."""
        return self.players.get(self._player_key(nickname))

    def is_running(self):
        return self.status == STATUS_RUNNING

    def check_bingo(self, session):
        """Authoritative bingo check (REQ-11)."""
        return session.card.is_bingo(session.marks)

    def record_bingo(self, session):
        """Declare the winner, end the round and add to the leaderboard (REQ-12, REQ-14)."""
        if session.nickname not in self.leaderboard:
            self.leaderboard.append(session.nickname)
        if self.winner_nickname is None:
            self.winner_nickname = session.nickname
        self.status = STATUS_FINISHED
        return self.snapshot()

    def snapshot(self):
        """Status, winner and leaderboard as JSON-ready data (REQ-16)."""
        return {
            "join_code": self.join_code,
            "topic_id": self.topic_id,
            "status": self.status,
            "winner": self.winner_nickname,
            "leaderboard": list(self.leaderboard),
            "player_count": len(self.players),
        }

    def verify_host(self, host_token):
        """Check the host token (REQ-23)."""
        provided = str(host_token or "")
        return hmac.compare_digest(provided, str(self.host_token))

    def close(self):
        """Close the game for all players."""
        self.status = STATUS_CLOSED
        return self.status

    @staticmethod
    def _player_key(nickname):
        return (nickname or "").strip().casefold()
