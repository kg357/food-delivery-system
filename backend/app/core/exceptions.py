
"""
Shared application exceptions.

These exceptions represent business-level failures that
may occur within application services and repositories.

The API layer translates application exceptions into
appropriate HTTP responses.

Application exceptions do not depend on FastAPI, allowing
business logic to remain independent of HTTP request
handling.
"""


# ============================================================
# Base Application Exception
# ============================================================

class ApplicationError(Exception):
    """
    Base exception for application-level failures.
    """

    pass


# ============================================================
# Resource Exceptions
# ============================================================

class ResourceNotFoundError(ApplicationError):
    """
    Indicate that a requested resource does not exist.
    """

    pass


class ResourceConflictError(ApplicationError):
    """
    Indicate that an operation conflicts with the current
    state of an existing resource.
    """

    pass


# ============================================================
# Validation Exceptions
# ============================================================

class InvalidOperationError(ApplicationError):
    """
    Indicate that an operation violates application
    business requirements.
    """

    pass


# ============================================================
# Authorization Exceptions
# ============================================================

class PermissionDeniedError(ApplicationError):
    """
    Indicate that a user is not authorized to perform
    a requested operation.
    """

    pass
