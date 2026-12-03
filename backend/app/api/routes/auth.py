
"""
FastAPI routes for user authentication.

This module provides the API endpoint through which users
authenticate using their registered email address and password.

Available endpoints:
    POST /auth/login:
        Authenticate a user and return an access token.

Request and response structures are defined by the
authentication schemas.

Credential verification, account status validation, and
access token generation are delegated to the authentication
service.

Following successful authentication, clients supply their
access token when accessing protected endpoints using the
following request header:

    Authorization: Bearer <token>
"""


from fastapi import APIRouter

from app.schemas.auth import LoginRequest, TokenResponse
from app.services.auth_service import login


# ============================================================
# Router Configuration
# ============================================================

# Authentication routes are registered with the main
# FastAPI application through this router.
router = APIRouter()


# ============================================================
# User Authentication
# ============================================================

@router.post(
    "/auth/login",
    response_model=TokenResponse,
    summary="Log in",
    description=(
        "Send the email and password in the request body. Returns an "
        "access token. Returns 401 for a wrong password or unknown "
        "email (same message for both) and 403 for a deactivated "
        "account."
    ),
)
def log_in(credentials: LoginRequest):
    """
    Authenticate a user using their email address and password.

    Args:
        credentials: Validated authentication request containing
            the user's email address and plain-text password.

    Returns:
        A TokenResponse containing the generated access token
        and its authentication scheme.

    HTTP Responses:
        200: Authentication completed successfully.
        401: The supplied email address or password is incorrect.
        403: Valid credentials were supplied for a deactivated
            account.
        422: The request failed schema validation.

    FastAPI validates incoming request data against LoginRequest
    before invoking the route handler.

    Authentication logic is delegated to the authentication
    service, while the TokenResponse model defines the
    structure of successful API responses.
    """

    return login(
        credentials.email,
        credentials.password,
    )
