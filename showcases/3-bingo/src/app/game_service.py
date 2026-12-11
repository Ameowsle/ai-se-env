# Implements: REQ-1, REQ-3, REQ-10, REQ-13, REQ-16, REQ-18, REQ-19, REQ-21, REQ-22, REQ-23, CLS-GameService
"""Coordinates games, players, marks and bingos in memory."""

import secrets
import threading

from .game import Game, STATUS_CLOSED, STATUS_RUNNING
from .word_list_service import WordListService

JOIN_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
JOIN_CODE_LENGTH = 6
MAX_NICKNAME_LENGTH = 24


class GameError(Exception):
    """A readable error message for the front end."""


class GameService:
    """In-memory game service; every public method is one HTTP JSON endpoint."""

    def __init__(self, word_list_service=None):
        self.word_list_service = word_list_service or WordListService()
        self.games = {}
        self._lock = threading.RLock()

    def create_game(self, topic_id):
        """Open a new game for ``topic_id`` and return join code and host token (REQ-1, REQ-5)."""
        topic_id = (topic_id or "").strip()
        if not topic_id:
            raise GameError("Please choose a topic.")
        try:
            words = self.word_list_service.get_words(topic_id)
        except ValueError as error:
            raise GameError(str(error))
        with self._lock:
            join_code = self._new_join_code()
            host_token = secrets.token_urlsafe(16)
            self.games[join_code] = Game.create(join_code, topic_id, host_token, words)
        return {"join_code": join_code, "host_token": host_token, "topic_id": topic_id}

    def join_game(self, join_code, nickname):
        """Join a game by code and nickname without an account (REQ-2, REQ-3, REQ-4, REQ-24)."""
        nickname = self._clean_nickname(nickname)
        with self._lock:
            game = self._find_game(join_code)
            if not game.is_running():
                raise GameError(self._ended_message(game))
            session = game.find_player(nickname)
            if session is None:
                session = game.add_player(nickname, game.words)
            return self._state(game, session)

    def get_state(self, join_code, nickname):
        """Return the complete state the front end needs in one payload (REQ-16, REQ-15)."""
        with self._lock:
            game, session = self._find_game_and_player(join_code, nickname)
            return self._state(game, session)

    def mark_word(self, join_code, nickname, word):
        """Record a mark and verify bingos authoritatively (REQ-10, REQ-11, REQ-12)."""
        with self._lock:
            game, session = self._find_game_and_player(join_code, nickname)
            if not game.is_running():
                raise GameError(self._ended_message(game))
            word = (word or "").strip()
            if not session.mark(word):
                raise GameError("'%s' is not on your card." % word)
            if game.check_bingo(session):
                game.record_bingo(session)
            return self._state(game, session)

    def unmark_word(self, join_code, nickname, word):
        """Remove a mark while the round is running (REQ-25)."""
        with self._lock:
            game, session = self._find_game_and_player(join_code, nickname)
            if not game.is_running():
                raise GameError(self._ended_message(game))
            session.unmark((word or "").strip())
            return self._state(game, session)

    def close_game(self, join_code, host_token):
        """Host-only action: close the game (REQ-23)."""
        with self._lock:
            game = self._find_game(join_code)
            if not game.verify_host(host_token):
                raise GameError("Only the host can close this game.")
            status = game.close()
        return {"join_code": game.join_code, "status": status}

    # -- helpers ---------------------------------------------------------

    def _state(self, game, session):
        state = session.snapshot()
        state.update(game.snapshot())
        return state

    def _new_join_code(self):
        while True:
            code = "".join(secrets.choice(JOIN_CODE_ALPHABET) for _ in range(JOIN_CODE_LENGTH))
            if code not in self.games:
                return code

    def _find_game(self, join_code):
        code = (join_code or "").strip().upper()
        game = self.games.get(code)
        if game is None:
            raise GameError("Unknown join code. Please check the code and try again.")
        return game

    def _find_game_and_player(self, join_code, nickname):
        game = self._find_game(join_code)
        session = game.find_player(nickname)
        if session is None:
            raise GameError("You have not joined this game yet. Join with the code and your nickname.")
        return game, session

    @staticmethod
    def _clean_nickname(nickname):
        nickname = (nickname or "").strip()
        if not nickname:
            raise GameError("Please enter a nickname.")
        if len(nickname) > MAX_NICKNAME_LENGTH:
            raise GameError("Please use a nickname of at most %d characters." % MAX_NICKNAME_LENGTH)
        return nickname

    @staticmethod
    def _ended_message(game):
        if game.status == STATUS_CLOSED:
            return "This game has been closed by the host."
        if game.status == STATUS_RUNNING:
            return "The game is running."
        return "This round has already finished."
