
"""
Security utilities for password hashing and authentication.

This module is responsible for:
    - Hashing passwords before persistent storage.
    - Verifying passwords against stored hashes.
    - Generating signed access tokens.
    - Validating access tokens and retrieving user identifiers.

Passwords are hashed using bcrypt, which generates a random
salt for each hash. Consequently, identical passwords can
produce different hashes while remaining verifiable.

Authentication tokens are JSON Web Tokens (JWTs), allowing
the backend to verify a user's identity without maintaining
a separate collection of active login sessions.
"""


from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core import config


# ============================================================
# Password Hashing and Verification
# ============================================================

def hash_password(password: str) -> str:
    """
    Generate a bcrypt hash from a plain-text password.

    Args:
        password: The plain-text password supplied by the user.

    Returns:
        A bcrypt hash represented as a string, suitable for
        storage in a JSON file.
    """

    # bcrypt operates on bytes and generates a random salt
    # to prevent identical passwords from sharing a hash.
    hashed = bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt(),
    )

    # Convert the hash to a string for JSON serialization.
    return hashed.decode("utf-8")


def verify_password(
    password: str,
    password_hash: str,
) -> bool:
    """
    Verify a password against its stored bcrypt hash.

    Args:
        password: The plain-text password supplied by the user.
        password_hash: The bcrypt hash retrieved from storage.

    Returns:
        True if the supplied password matches the stored hash.
        False if the password is incorrect or the hash cannot
        be processed.
    """

    try:
        # bcrypt extracts the salt from the stored hash and
        # determines whether the supplied password matches.
        return bcrypt.checkpw(
            password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )

    except ValueError:
        # Invalid hashes should result in failed authentication
        # rather than an unhandled application error.
        return False


# ============================================================
# Access Token Generation
# ============================================================

def create_access_token(user_id: str, role: str) -> str:
    """
    Generate a signed JWT access token for an authenticated user.

    Args:
        user_id: The unique identifier of the authenticated user.
        role: The user's account role at the time of login.

    Returns:
        A signed JSON Web Token represented as a string.

    The token contains the user's identity, account role,
    and expiration time. The backend retrieves the user's
    current role from storage when processing authenticated
    requests rather than relying solely on the token.
    """

    # Calculate the expiration time using UTC to avoid
    # inconsistencies caused by local time zones.
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=config.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    # JWT claims describe the identity and validity of the token.
    payload = {
        "sub": user_id,
        "role": role,
        "exp": expires_at,
    }

    # Sign the token using the configured secret and algorithm.
    return jwt.encode(
        payload,
        config.JWT_SECRET,
        algorithm=config.JWT_ALGORITHM,
    )


# ============================================================
# Access Token Validation
# ============================================================

def decode_access_token(token: str) -> str | None:
    """
    Validate an access token and retrieve its user identifier.

    Args:
        token: The encoded JWT supplied by the client.

    Returns:
        The user identifier contained in a valid token.
        None if the token is invalid, expired, malformed,
        or does not contain a string user identifier.
    """

    try:
        # Verify the token's signature and expiration using
        # the configured secret and permitted algorithm.
        payload = jwt.decode(
            token,
            config.JWT_SECRET,
            algorithms=[config.JWT_ALGORITHM],
        )

    except jwt.PyJWTError:
        # Invalid or expired tokens must not be accepted
        # as evidence of an authenticated user's identity.
        return None

    # The subject claim identifies the authenticated user.
    user_id = payload.get("sub")

    # Reject tokens containing a missing or invalid identifier.
    if not isinstance(user_id, str):
        return None

    return user_id
