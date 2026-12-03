
"""
Tests for the authentication API routes.

These tests verify:
    - Successful authentication using valid credentials.
    - Case-insensitive email authentication.
    - Rejection of incorrect passwords and unknown emails.
    - Rejection of incorrectly structured login requests.
    - Rejection of deactivated accounts.
    - Integration between registration and authentication.
    - Authentication across separate test client instances.
    - Rejection of previously issued tokens after deactivation.

Tests use the application's actual authentication routes,
security utilities, and customer service.

Customer account records are isolated through temporary
JSON storage.

Feature-specific authorization tests are maintained in
their corresponding route test files.
"""


import pytest
from fastapi.testclient import TestClient

from app.main import app


# ============================================================
# Test Fixtures
# ============================================================


@pytest.fixture
def client(authenticated_api_client):
    """
    Provide a client using genuine authentication and
    isolated customer account storage.
    """

    return authenticated_api_client



# ============================================================
# Test Utilities
# ============================================================

def log_in(
    client,
    email="ana@example.com",
    password="Password123",
):
    """
    Submit a login request using the supplied credentials.

    Args:
        client: FastAPI test client.
        email: Email address supplied during authentication.
        password: Plain-text password supplied during login.

    Returns:
        The HTTP response produced by the authentication endpoint.
    """

    return client.post(
        "/auth/login",
        json={
            "email": email,
            "password": password,
        },
    )


def register(client, email="ana@example.com"):
    """
    Register a customer using the public registration endpoint.

    Args:
        client: FastAPI test client.
        email: Email address assigned to the test account.

    Returns:
        The HTTP response produced by the registration endpoint.

    Using the actual registration endpoint allows authentication
    tests to operate on realistically created customer accounts.
    """

    return client.post(
        "/customers/register",
        json={
            "name": "Ana",
            "email": email,
            "password": "Password123",
        },
    )


# ============================================================
# Successful Authentication
# ============================================================

def test_login_with_valid_credentials_returns_a_token(client):
    """
    Verify that valid credentials produce a bearer access token.

    A registered customer should receive HTTP 200, the bearer
    token type, and a nonempty access token.
    """

    register(client)

    response = log_in(client)

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


def test_login_ignores_email_capitalization(client):
    """
    Verify that email capitalization does not affect authentication.

    An email address with different capitalization should identify
    the same registered customer account.
    """

    register(client)

    assert log_in(
        client,
        email="ANA@Example.com",
    ).status_code == 200


# ============================================================
# Invalid Authentication Credentials
# ============================================================

def test_wrong_password_returns_401(client):
    """
    Verify that an incorrect password is rejected.

    Providing an existing email address must not authenticate
    the user without the associated valid password.
    """

    register(client)

    assert log_in(
        client,
        password="WrongPassword",
    ).status_code == 401


def test_unknown_email_returns_the_same_401_as_a_wrong_password(
    client,
):
    """
    Verify that unknown emails and incorrect passwords produce
    equivalent authentication error responses.

    Using the same error message avoids explicitly revealing
    whether an email address is registered.
    """

    register(client)

    wrong_password = log_in(
        client,
        password="WrongPassword",
    )

    unknown_email = log_in(
        client,
        email="nobody@example.com",
    )

    assert unknown_email.status_code == 401
    assert unknown_email.json() == wrong_password.json()


# ============================================================
# Authentication Request Validation
# ============================================================

def test_login_does_not_accept_credentials_in_the_url(client):
    """
    Verify that login credentials must be supplied in the body.

    Providing credentials exclusively through URL query
    parameters must not satisfy the login request schema.
    """

    register(client)

    response = client.post(
        "/auth/login?email=ana@example.com&password=Password123",
    )

    assert response.status_code == 422


def test_login_rejects_extra_fields(client):
    """
    Verify that unsupported login request properties are rejected.

    Clients must not be able to supply an account role through
    the login request.
    """

    register(client)

    response = client.post(
        "/auth/login",
        json={
            "email": "ana@example.com",
            "password": "Password123",
            "role": "admin",
        },
    )

    assert response.status_code == 422


# ============================================================
# Account Activation Restrictions
# ============================================================

def test_deactivated_account_cannot_log_in(
    client,
    add_account,
):
    """
    Verify that deactivated accounts cannot authenticate.

    Correct credentials for an inactive account should produce
    HTTP 403 rather than a valid access token.
    """

    add_account(
        "c1",
        email="ana@example.com",
        active=False,
    )

    assert log_in(client).status_code == 403


# ============================================================
# Authentication Lifecycle Integration
# ============================================================

def test_register_login_use_token_and_log_in_again_later(client):
    """
    Verify the authentication lifecycle across multiple requests.

    This test registers a customer, authenticates the account,
    accesses a protected endpoint, and authenticates again
    using a separate test client.

    Creating a second TestClient verifies that authentication
    does not depend on state stored in the original client.

    Both clients use the same application and temporary customer
    storage. This does not constitute a full server restart test.
    """

    customer = register(client).json()

    token = log_in(client).json()["access_token"]

    # Access a protected customer endpoint using the issued token.
    own = client.get(
        f"/customers/{customer['id']}",
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    assert own.status_code == 200

    # Authenticate again using a separate test client instance.
    restarted = TestClient(app)

    again = log_in(restarted)

    assert again.status_code == 200

    assert restarted.get(
        f"/customers/{customer['id']}",
        headers={
            "Authorization": (
                f"Bearer {again.json()['access_token']}"
            )
        },
    ).json()["id"] == customer["id"]


# ============================================================
# Token Invalidation After Account Deactivation
# ============================================================


def test_regression_token_issued_before_deactivation_stops_working(
    client,
):
    """
    Verify that account deactivation prevents further authentication.

    An access token may remain cryptographically valid after
    its associated account has been deactivated.

    Protected endpoints must retrieve current account status
    rather than relying exclusively on token validity.

    This test verifies that:
        - An active customer can access a protected endpoint.
        - The customer can successfully deactivate their account.
        - Previously issued access tokens stop providing access.
        - Correct credentials cannot produce a new access token
          after the associated account has been deactivated.
    """

    registration = register(client)

    assert registration.status_code == 201

    customer = registration.json()

    login = log_in(client)

    assert login.status_code == 200

    token = login.json()["access_token"]

    headers = {
        "Authorization": f"Bearer {token}"
    }

    # Confirm that authentication succeeds before deactivation.
    assert client.get(
        f"/customers/{customer['id']}",
        headers=headers,
    ).status_code == 200

    # Deactivate the account using its existing access token.
    deactivation = client.post(
        f"/customers/{customer['id']}/deactivate",
        headers=headers,
    )

    assert deactivation.status_code == 200
    assert deactivation.json()["active"] is False

    # Previously issued tokens must no longer authorize access.
    assert client.get(
        f"/customers/{customer['id']}",
        headers=headers,
    ).status_code == 403

    # Valid credentials must not allow a deactivated
    # account to obtain a replacement access token.
    assert log_in(client).status_code == 403

