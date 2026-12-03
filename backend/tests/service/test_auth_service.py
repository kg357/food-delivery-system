
"""
Tests for the authentication service.

These tests verify:
    - Successful authentication using valid credentials.
    - Rejection of incorrect passwords.
    - Consistent errors for invalid authentication credentials.
    - Rejection of deactivated accounts.
    - Identification of accounts through access tokens.
    - Rejection of invalid access tokens.
    - Rejection of tokens associated with missing accounts.
    - Retrieval of current account roles from persistent storage.

The actual authentication service, security utilities,
and customer repository are used with temporary JSON storage.

Tests invoke service functions directly without submitting
HTTP requests through FastAPI.

Password hashing and token encoding are tested independently
in the core security test suite.
"""


import pytest
from fastapi import HTTPException

from app.core.security import create_access_token
from app.services.auth_service import (
    get_user_from_token,
    login,
)


# ============================================================
# Test Constants
# ============================================================

ACCOUNT_ID = "c1"
EMAIL = "ana@example.com"
PASSWORD = "Password123"


# ============================================================
# Successful Authentication
# ============================================================

def test_login_returns_a_token_that_identifies_the_user(
    customers_file,
    add_account,
):
    """
    Verify that valid credentials produce an access token.

    The generated token should identify the registered
    account when passed to the authentication service.

    The resulting authentication context should contain
    the expected account identifier, role, and activation
    status.
    """

    add_account(
        ACCOUNT_ID,
        email=EMAIL,
    )

    result = login(
        EMAIL,
        PASSWORD,
        customers_file,
    )

    assert result.token_type == "bearer"
    assert result.access_token

    user = get_user_from_token(
        result.access_token,
        customers_file,
    )

    assert user == {
        "id": ACCOUNT_ID,
        "role": "customer",
        "active": True,
    }


# ============================================================
# Invalid Authentication Credentials
# ============================================================

def test_wrong_password_is_401(
    customers_file,
    add_account,
):
    """
    Verify that incorrect passwords are rejected.

    An existing email address must not authenticate
    an account without its associated valid password.
    """

    add_account(
        ACCOUNT_ID,
        email=EMAIL,
    )

    with pytest.raises(HTTPException) as error:
        login(
            EMAIL,
            "WrongPassword",
            customers_file,
        )

    assert error.value.status_code == 401


def test_unknown_email_gives_the_same_401_and_message(
    customers_file,
    add_account,
):
    """
    Verify that unknown emails and incorrect passwords
    produce equivalent authentication errors.

    Returning the same status and error message avoids
    explicitly revealing whether an email address belongs
    to an existing account.
    """

    add_account(
        ACCOUNT_ID,
        email=EMAIL,
    )

    with pytest.raises(HTTPException) as wrong_password:
        login(
            EMAIL,
            "WrongPassword",
            customers_file,
        )

    with pytest.raises(HTTPException) as unknown_email:
        login(
            "nobody@example.com",
            PASSWORD,
            customers_file,
        )

    assert wrong_password.value.status_code == 401
    assert unknown_email.value.status_code == 401

    assert (
        unknown_email.value.detail
        == wrong_password.value.detail
    )


# ============================================================
# Deactivated Account Authentication
# ============================================================

@pytest.mark.parametrize(
    ("password", "expected_status"),
    [
        ("Password123", 403),
        ("WrongPassword", 401),
    ],
    ids=[
        "valid-credentials",
        "invalid-credentials",
    ],
)
def test_deactivated_account_login_is_rejected(
    customers_file,
    add_account,
    password,
    expected_status,
):
    """
    Verify that deactivated accounts cannot authenticate.

    Correct credentials for a deactivated account should
    produce HTTP 403.

    Incorrect credentials should still produce HTTP 401,
    avoiding explicit disclosure of the account's
    activation status to an unauthenticated caller.
    """

    add_account(
        ACCOUNT_ID,
        email=EMAIL,
        active=False,
    )

    with pytest.raises(HTTPException) as error:
        login(
            EMAIL,
            password,
            customers_file,
        )

    assert error.value.status_code == expected_status


# ============================================================
# Access Token Validation
# ============================================================

def test_get_user_from_invalid_token_is_401(
    customers_file,
):
    """
    Verify that malformed tokens cannot identify accounts.

    Invalid token contents should result in HTTP 401
    rather than an unhandled decoding exception.
    """

    with pytest.raises(HTTPException) as error:
        get_user_from_token(
            "garbage",
            customers_file,
        )

    assert error.value.status_code == 401


def test_get_user_for_missing_account_is_401(
    customers_file,
):
    """
    Verify that a valid token cannot authenticate an
    account that does not exist in persistent storage.

    Cryptographic token validity alone is insufficient
    to establish an authenticated identity.
    """

    token = create_access_token(
        "missing-customer",
        "customer",
    )

    with pytest.raises(HTTPException) as error:
        get_user_from_token(
            token,
            customers_file,
        )

    assert error.value.status_code == 401


def test_get_user_for_deactivated_account_is_403(
    customers_file,
    add_account,
):
    """
    Verify that deactivated accounts cannot use valid tokens.

    The authentication service must retrieve current
    account activation status rather than relying solely
    on the validity of the access token.
    """

    add_account(
        ACCOUNT_ID,
        active=False,
    )

    token = create_access_token(
        ACCOUNT_ID,
        "customer",
    )

    with pytest.raises(HTTPException) as error:
        get_user_from_token(
            token,
            customers_file,
        )

    assert error.value.status_code == 403


# ============================================================
# Account Role Resolution
# ============================================================

def test_get_user_uses_stored_account_role(
    customers_file,
    add_account,
):
    """
    Verify that account roles are retrieved from storage.

    A signed token containing an administrator role must
    not grant administrator privileges when the associated
    account is registered as an ordinary customer.

    The authentication service must return the account's
    current stored role rather than the token's role claim.
    """

    add_account(
        ACCOUNT_ID,
        role="customer",
    )

    token = create_access_token(
        ACCOUNT_ID,
        "admin",
    )

    user = get_user_from_token(
        token,
        customers_file,
    )

    assert user == {
        "id": ACCOUNT_ID,
        "role": "customer",
        "active": True,
    }
