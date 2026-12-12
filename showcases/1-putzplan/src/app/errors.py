# Implements: REQ-20, CLS-ChoreCli, CLS-ChoreService
"""User facing errors raised by the service layer and printed by the CLI."""


class ChoreError(Exception):
    """Raised when a command cannot be completed.

    The CLI prints the message to stderr (without the ``error:`` prefix baked
    in here) and exits with a non-zero exit code.  Nothing is written to the
    JSON file when this exception is raised before a ``save`` call.
    """
