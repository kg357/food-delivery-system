
"""
Tests for application security utilities.

These tests verify:
    - Password hashing does not retain plain-text passwords.
    - Repeated password hashing uses independent salts.
    - Correct passwords can be verified.
    - Incorrect passwords are rejected.
    - Malformed password hashes are handled safely.
    - Access tokens preserve authenticated user identifiers.
    - Modified and malformed tokens are rejected.
    - Tokens signed with incorrect secrets are rejected.
    - Expired tokens are rejected.
    - Tokens without valid subject identifiers are rejected.

These tests exercise the password and access token utilities
independently of authentication services and API routes.

Password hashing costs are reduced through the shared
fast_password_hashing fixture.
"""


import jwt
import pytest

from app.core import config
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


# ============================================================
# Test Constants
# ============================================================

PASSWORD = "Password123"
USER_ID = "customer-1"
ROLE = "customer"


# ============================================================
# Password Hashing
# ============================================================

def test_hash_is_not_the_plain_password():
    """
    Verify that password hashing does not retain the
    supplied plain-text password.
    """

    hashed = hash_password(PASSWORD)

    assert hashed != PASSWORD
    assert PASSWORD not in hashed


def test_same_password_gets_a_different_hash_each_time():
    """
    Verify that repeated password hashing produces
    different hashes.

    bcrypt generates a random salt for each hash.

    Identical passwords should therefore produce
    independently salted password hashes.
    """

    first_hash = hash_password(PASSWORD)
    second_hash = hash_password(PASSWORD)

    assert first_hash != second_hash


# ============================================================
# Password Verification
# ============================================================

def test_correct_password_verifies():
    """
    Verify that a correct password matches its stored hash.
    """

    hashed = hash_password(PASSWORD)

    assert verify_password(
        PASSWORD,
        hashed,
    )


def test_wrong_password_does_not_verify():
    """
    Verify that an incorrect password cannot authenticate.

    Password verification must remain case-sensitive.
    """

    hashed = hash_password(PASSWORD)

    assert not verify_password(
        "password123",
        hashed,
    )


@pytest.mark.parametrize(
    "invalid_hash",
    [
        "not-a-bcrypt-hash",
        "",
    ],
    ids=[
        "malformed",
        "empty",
    ],
)
def test_malformed_stored_hash_does_not_verify_or_crash(
    invalid_hash,
):
    """
    Verify that malformed password hashes are rejected safely.

    Invalid stored hash information must produce a failed
    verification rather than propagate a bcrypt exception.
    """

    assert verify_password(
        PASSWORD,
        invalid_hash,
    ) is False


# ============================================================
# Access Token Generation
# ============================================================

def test_token_round_trip_returns_the_user_id():
    """
    Verify that generated access tokens can be decoded.

    Decoding a valid token should recover the original
    authenticated user identifier.
    """

    token = create_access_token(
        USER_ID,
        ROLE,
    )

    assert decode_access_token(token) == USER_ID


def test_access_token_contains_expected_claims():
    """
    Verify that access tokens contain the expected claims.

    Tokens must include the subject identifier, account
    role, and expiration time.

    The token is decoded using the configured signing
    secret and algorithm to verify its actual contents.

    The presence of a role claim does not establish
    authorization; current account roles are retrieved
    separately during authentication.
    """

    token = create_access_token(
        USER_ID,
        ROLE,
    )

    payload = jwt.decode(
        token,
        config.JWT_SECRET,
        algorithms=[config.JWT_ALGORITHM],
    )

    assert payload["sub"] == USER_ID
    assert payload["role"] == ROLE
    assert "exp" in payload


# ============================================================
# Access Token Signature Validation
# ============================================================

def test_tampered_token_is_rejected():
    """
    Verify that modifying a signed access token invalidates it.

    The original token is changed after signing.

    Signature validation must reject the modified token
    rather than return an authenticated user identifier.
    """

    token = create_access_token(
        USER_ID,
        ROLE,
    )

    assert decode_access_token(
        token + "x"
    ) is None


def test_token_signed_with_another_secret_is_rejected(
    monkeypatch,
):
    """
    Verify that tokens signed with an incorrect secret
    cannot be decoded successfully.

    The signing secret is temporarily replaced while
    creating the token, then restored before validation.
    """

    with monkeypatch.context() as other_secret:
        other_secret.setattr(
            config,
            "JWT_SECRET",
            "a-different-test-secret-" * 3,
        )

        token = create_access_token(
            USER_ID,
            ROLE,
        )

    # Validation uses the original configured secret,
    # which does not match the token's signing secret.
    assert decode_access_token(token) is None


# ============================================================
# Malformed Access Tokens
# ============================================================

@pytest.mark.parametrize(
    "token",
    [
        "garbage",
        "",
    ],
    ids=[
        "malformed",
        "empty",
    ],
)
def test_garbage_is_rejected(token):
    """
    Verify that invalid token strings are rejected safely.

    Malformed and empty token values must return None
    rather than propagate a token decoding exception.
    """

    assert decode_access_token(token) is None


# ============================================================
# Access Token Expiration
# ============================================================

def test_expired_token_is_rejected(monkeypatch):
    """
    Verify that expired access tokens cannot authenticate users.

    A negative token lifetime produces a token whose
    expiration time has already passed.

    This allows expiration to be tested without introducing
    delays into the automated test suite.
    """

    monkeypatch.setattr(
        config,
        "ACCESS_TOKEN_EXPIRE_MINUTES",
        -1,
    )

    token = create_access_token(
        USER_ID,
        ROLE,
    )

    assert decode_access_token(token) is None


# ============================================================
# Access Token Subject Validation
# ============================================================

def test_token_without_a_user_id_is_rejected():
    """
    Verify that signed tokens require a subject identifier.

    A token may have a valid signature while still lacking
    the information required to identify a user.

    Tokens without a subject claim must be rejected.
    """

    token = jwt.encode(
        {
            "role": ROLE,
        },
        config.JWT_SECRET,
        algorithm=config.JWT_ALGORITHM,
    )

    assert decode_access_token(token) is None


@pytest.mark.parametrize(
    "subject",
    [
        None,
        123,
        True,
    ],
    ids=[
        "null",
        "integer",
        "boolean",
    ],
)
def test_token_with_invalid_user_id_is_rejected(subject):
    """
    Verify that token subject identifiers must be strings.

    Tokens containing invalid subject types must be
    rejected even when signed using the correct secret.
    """

    token = jwt.encode(
        {
            "sub": subject,
            "role": ROLE,
        },
        config.JWT_SECRET,
        algorithm=config.JWT_ALGORITHM,
    )

    assert decode_access_token(token) is None
