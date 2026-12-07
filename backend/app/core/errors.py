"""Server errors: the response names the failed operation, the exception goes to the error log."""

import logging

from fastapi import HTTPException, status

logger = logging.getLogger(__name__)


def server_error(operation: str, error: BaseException | None = None) -> HTTPException:
    """Log a failed operation with its traceback and return the 500 to raise for it.

    The response carries only the operation's name: exception text names file paths and library
    internals (docs/user-guide/configuration.md, Security Best Practices).

    Args:
        operation: What failed, as the client should see it, e.g. "Error generating charts"
        error: The exception that caused the failure, if any; logged, never returned

    Returns:
        The HTTPException to raise, chained ``from error`` when there is one
    """
    logger.error("%s", operation, exc_info=error)
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=operation)
