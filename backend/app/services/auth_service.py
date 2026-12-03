
"""
Business logic for user authentication and identification.

The authentication service is responsible for:
    - Retrieving accounts using supplied login credentials.
    - Verifying passwords against stored bcrypt hashes.
    - Preventing deactivated accounts from authenticating.
    - Issuing access tokens following successful authentication.
    - Identifying authenticated users through access tokens.

Account information is retrieved from persistent storage
when identifying an authenticated user. This ensures that
changes to account roles and activation status are reflected
in subsequent authenticated requests, including requests
using previously issued tokens.

Password hashing and token operations are delegated to
the security utilities in app/core/security.py.
"""


from pathlib import Path

from fastapi import HTTPException

from app.core.security import (
    create_access_token,
    decode_access_token,
    verify_password,
)
from app.repositories.customer_repository import (
    load_customer_by_email,
    load_customer_by_id,
)
from app.schemas.auth import TokenResponse


# ============================================================
# User Authentication
# ============================================================

def login(
    email: str,
    password: str,
    path: Path | None = None,
) -> TokenResponse:
    """
    Authenticate a user and generate an access token.

    Args:
        email: Email address supplied during login.
        password: Plain-text password supplied during login.
        path: Optional alternative customer storage path.

    Returns:
        A TokenResponse containing the generated access token
        and its authentication scheme.

    Raises:
        HTTPException:
            401 if the supplied email or password is incorrect.
            403 if the credentials are valid but the account
                has been deactivated.

    Unknown email addresses and incorrect passwords produce
    the same HTTP error response to avoid explicitly revealing
    whether an email address is registered.
    """

    # Retrieve the account associated with the supplied email.
    record = load_customer_by_email(email, path)

    # Reject unknown accounts and incorrect passwords using
    # the same response.
    if record is None or not verify_password(
        password,
        record["password_hash"],
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Check activation status only after verifying credentials
    # to avoid disclosing account status to unauthenticated users.
    if not record["active"]:
        raise HTTPException(
            status_code=403,
            detail="This account has been deactivated.",
        )

    # Issue a signed access token containing the authenticated
    # user's identifier and current account role.
    return TokenResponse(
        access_token=create_access_token(
            record["id"],
            record["role"],
        ),
    )


# ============================================================
# Authenticated User Identification
# ============================================================

def get_user_from_token(
    token: str,
    path: Path | None = None,
) -> dict:
    """
    Identify an authenticated user from an access token.

    Args:
        token: Encoded access token supplied by the client.
        path: Optional alternative customer storage path.

    Returns:
        A dictionary containing:
            id: Unique identifier of the authenticated user.
            role: Current account role.
            active: Current account activation status.

    Raises:
        HTTPException:
            401 if the token is invalid or expired, or if the
                associated account no longer exists.
            403 if the associated account has been deactivated.

    The token establishes the user's identity, while persistent
    account records provide their current authorization role
    and activation status.
    """

    # Use a consistent authentication error for invalid tokens
    # and tokens associated with accounts that no longer exist.
    unauthorized = HTTPException(
        status_code=401,
        detail="Invalid or expired token.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # Validate the token and extract its user identifier.
    user_id = decode_access_token(token)

    if user_id is None:
        raise unauthorized

    # Retrieve current account information rather than relying
    # exclusively on information stored in the access token.
    record = load_customer_by_id(user_id, path)

    if record is None:
        raise unauthorized

    # Reject previously authenticated users if their account
    # has subsequently been deactivated.
    if not record["active"]:
        raise HTTPException(
            status_code=403,
            detail="This account has been deactivated.",
        )

    # Return only the account properties required by the
    # application's authentication and authorization mechanisms.
    return {
        "id": record["id"],
        "role": record["role"],
        "active": record["active"],
    }
