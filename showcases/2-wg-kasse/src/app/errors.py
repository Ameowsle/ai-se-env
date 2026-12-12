# Implements: REQ-12, CLS-ApiError
"""Error type rendered as a JSON error response by the request handler."""


class ApiError(Exception):
    """An error with an HTTP status that is rendered as JSON."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message
