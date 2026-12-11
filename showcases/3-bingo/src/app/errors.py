# Implements: REQ-5, REQ-8, REQ-13, REQ-22
class GameError(ValueError):
    """Base class for errors that should be shown to a client."""


class WordListError(GameError):
    """The requested word list is missing or invalid."""


class UnauthorizedError(GameError):
    """The supplied host token is not valid for this game."""


class NotFoundError(GameError):
    """The requested game or player does not exist."""
