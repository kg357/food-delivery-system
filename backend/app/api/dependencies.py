
"""
Shared authentication and authorization dependencies.

This module provides reusable FastAPI dependencies for
identifying authenticated users and restricting access
to protected API endpoints.

Its responsibilities include:
    - Extracting bearer tokens from request headers.
    - Identifying authenticated users.
    - Rejecting invalid or expired authentication tokens.
    - Restricting endpoint access according to account roles.

FastAPI executes dependencies before invoking route handlers.
The values returned by dependencies are supplied to the
associated route handlers as arguments.

Authenticated user dictionaries contain:
    id: Unique identifier of the authenticated user.
    role: Current account role.
    active: Current account activation status.

Dependencies may be overridden during testing to simulate
authenticated users without generating access tokens or
accessing persistent customer records.
"""


from fastapi import Depends, HTTPException, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)

from app.core.roles import ADMIN, CUSTOMER, RESTAURANT_OWNER
from app.services.auth_service import get_user_from_token


# ============================================================
# Public Module Exports
# ============================================================

# Role constants are defined in app.core.roles and re-exported
# here to maintain compatibility with existing imports.
__all__ = [
    "ADMIN",
    "CUSTOMER",
    "RESTAURANT_OWNER",
    "get_current_user",
    "require_role",
]


# ============================================================
# Bearer Authentication Configuration
# ============================================================

# Extract bearer credentials from the Authorization header.
#
# Disabling automatic error responses allows the dependency
# to provide consistent HTTP 401 responses for missing or
# unsupported authentication credentials.
#
# HTTPBearer also registers the authentication scheme in
# FastAPI's generated OpenAPI documentation.
_bearer_scheme = HTTPBearer(auto_error=False)


# ============================================================
# Authenticated User Identification
# ============================================================

def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        _bearer_scheme
    ),
) -> dict:
    """
    Identify the authenticated user making the current request.

    Args:
        credentials: Bearer authentication credentials extracted
            from the request's Authorization header.

    Returns:
        A dictionary containing the authenticated user's ID,
        current account role, and activation status.

    Raises:
        HTTPException:
            401 if authentication credentials are missing,
                invalid, or expired, or if the account no
                longer exists.
            403 if the associated account is deactivated.

    User identity is established through the supplied access
    token rather than identifiers provided in the request
    body, URL, or query parameters.

    Token validation and account retrieval are delegated
    to the authentication service.
    """

    # Reject requests that do not contain bearer credentials.
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Validate the token and retrieve current account information.
    return get_user_from_token(credentials.credentials)


# ============================================================
# Role-Based Authorization
# ============================================================

def require_role(*allowed_roles: str):
    """
    Construct a dependency that restricts access by account role.

    Args:
        *allowed_roles: One or more account roles permitted
            to access the protected endpoint.

    Returns:
        A dependency function that returns the authenticated
        user when their account role is permitted.

    The returned dependency raises HTTP 403 when the user's
    role is not included in the permitted role collection.

    Usage:
        @router.post("/restaurants")
        def create(
            user: dict = Depends(
                require_role(RESTAURANT_OWNER)
            ),
        ):
            ...

    Authentication occurs through get_current_user before
    the user's role is evaluated.
    """

    def check_role(
        user: dict = Depends(get_current_user),
    ) -> dict:
        """
        Verify that an authenticated user has a permitted role.

        Args:
            user: Authenticated user's account information.

        Returns:
            The authenticated user dictionary if their role
            is permitted.

        Raises:
            HTTPException:
                403 if the user's role is not permitted
                    to access the protected endpoint.

        The permitted roles are captured from the enclosing
        require_role function.
        """

        if user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "You do not have permission "
                    "to perform this action"
                ),
            )

        return user

    return check_role


# ============================================================
# Dependency Overrides in Tests
# ============================================================

# FastAPI dependencies may be temporarily overridden to
# simulate authenticated users during isolated route tests.
#
# Example:
#
# app.dependency_overrides[get_current_user] = lambda: {
#     "id": "owner-1",
#     "role": "restaurant_owner",
#     "active": True,
# }
#
# Perform requests using the configured test client.
#
# app.dependency_overrides.clear()
#
# Overrides should be removed after each test to prevent
# authentication state from affecting subsequent tests.
