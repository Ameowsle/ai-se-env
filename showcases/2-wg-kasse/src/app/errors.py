# Implements: REQ-12, REQ-18, REQ-26
"""Small exception hierarchy used to translate domain errors into HTTP status codes."""


class ApiError(Exception):
    """Base class for errors that map onto a JSON HTTP error response."""

    status = 500

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class ValidationError(ApiError):
    """Invalid request payload -> HTTP 400."""

    status = 400


class NotFoundError(ApiError):
    """Unknown resource or endpoint -> HTTP 404."""

    status = 404
