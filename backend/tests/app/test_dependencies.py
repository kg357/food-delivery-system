
"""
Tests for shared authentication and authorization dependencies.

These tests verify:
    - Identification of authenticated users.
    - The structure of authenticated user information.
    - Rejection of missing and malformed access tokens.
    - Rejection of incorrectly signed and expired tokens.
    - Rejection of tokens associated with nonexistent accounts.
    - Rejection of deactivated accounts.
    - Retrieval of current account roles from persistent storage.
    - Enforcement of single-role and multiple-role restrictions.
    - Support for authentication dependency overrides.

A minimal FastAPI application is used to test authentication
dependencies independently of production route handlers.

Tests use genuine access tokens and isolated customer storage
unless authentication is explicitly overridden.
"""


import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.api.dependencies import (
    ADMIN,
    CUSTOMER,
    RESTAURANT_OWNER,
    get_current_user,
    require_role,
)
from app.core import config
from app.core.security import create_access_token


# ============================================================
# Test Application and Fixtures
# ============================================================

@pytest.fixture
def app():
    """
    Create a minimal FastAPI application for dependency testing.

    The application provides three endpoints with different
    authentication and authorization requirements:

        /who-am-i:
            Requires an authenticated user of any role.

        /customer-only:
            Requires an authenticated customer.

        /owner-or-admin:
            Requires an authenticated restaurant owner
            or administrator.

    Dependency overrides are removed during fixture teardown
    to prevent authentication state from leaking between tests.
    """

    app = FastAPI()

    @app.get("/who-am-i")
    def who_am_i(user: dict = Depends(get_current_user)):
        """Return the authenticated user's account information."""
        return user

    @app.get("/customer-only")
    def customer_only(user: dict = Depends(require_role(CUSTOMER))):
        """Return the user only if they have the customer role."""
        return user

    @app.get("/owner-or-admin")
    def owner_or_admin(
        user: dict = Depends(
            require_role(RESTAURANT_OWNER, ADMIN)
        ),
    ):
        """Return the user if either permitted role matches."""
        return user

    yield app

    # Prevent authentication overrides from affecting other tests.
    app.dependency_overrides.clear()


@pytest.fixture
def client(app, customers_file):
    """
    Provide a test client using the isolated application.

    The customers_file fixture redirects account retrieval
    to temporary JSON storage.
    """

    return TestClient(app)


# ============================================================
# Test Utilities
# ============================================================

def as_user(app, role):
    """
    Override authentication to simulate a user with a given role.

    Args:
        app: FastAPI application receiving the dependency override.
        role: Account role assigned to the simulated user.

    This utility bypasses token validation so tests can verify
    dependency override behaviour independently.
    """

    app.dependency_overrides[get_current_user] = lambda: {
        "id": f"{role}-1",
        "role": role,
        "active": True,
    }


# ============================================================
# Authenticated User Identification
# ============================================================

def test_valid_token_returns_the_agreed_shape(
    client,
    add_account,
    auth_headers,
):
    """
    Verify that a valid token identifies the associated account.

    The returned authentication context must contain the
    expected identifier, role, and activation status.
    """

    add_account("customer-1")

    response = client.get(
        "/who-am-i",
        headers=auth_headers("customer-1"),
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": "customer-1",
        "role": CUSTOMER,
        "active": True,
    }


# ============================================================
# Access Token Validation
# ============================================================

def test_missing_token_returns_401(client):
    """
    Verify that protected endpoints reject unauthenticated requests.
    """

    response = client.get("/who-am-i")

    assert response.status_code == 401


def test_garbage_token_returns_401(client):
    """
    Verify that a malformed bearer token is rejected.

    Invalid token contents must produce HTTP 401 rather
    than an unhandled token decoding exception.
    """

    response = client.get(
        "/who-am-i",
        headers={
            "Authorization": "Bearer not-a-real-token"
        },
    )

    assert response.status_code == 401


def test_token_signed_with_another_secret_returns_401(
    client,
    add_account,
    monkeypatch,
):
    """
    Verify that tokens signed with another secret are rejected.

    A token associated with an existing account must still
    have a valid signature before it can be accepted.
    """

    add_account("customer-1")

    # Temporarily replace the signing secret while generating
    # the token, then restore it before authenticating.
    #
    # context() limits this replacement to the current block
    # without undoing the temporary customer storage setup.
    with monkeypatch.context() as other_secret:
        other_secret.setattr(
            config,
            "JWT_SECRET",
            "a-different-secret-" * 3,
        )

        forged = create_access_token("customer-1", CUSTOMER)

    response = client.get(
        "/who-am-i",
        headers={
            "Authorization": f"Bearer {forged}"
        },
    )

    assert response.status_code == 401


def test_expired_token_returns_401(
    client,
    add_account,
    auth_headers,
    monkeypatch,
):
    """
    Verify that an expired access token cannot authenticate a user.

    A negative token lifetime produces an already expired token,
    allowing expiration to be tested without introducing delays.
    """

    add_account("customer-1")

    monkeypatch.setattr(
        config,
        "ACCESS_TOKEN_EXPIRE_MINUTES",
        -1,
    )

    headers = auth_headers("customer-1")

    response = client.get(
        "/who-am-i",
        headers=headers,
    )

    assert response.status_code == 401


# ============================================================
# Account Status and Role Validation
# ============================================================

def test_token_for_an_account_that_does_not_exist_returns_401(
    client,
    auth_headers,
):
    """
    Verify that a valid token cannot authenticate a missing account.

    Cryptographic token validity alone is insufficient.
    The associated account must also exist in persistent storage.
    """

    response = client.get(
        "/who-am-i",
        headers=auth_headers("ghost"),
    )

    assert response.status_code == 401


def test_deactivated_account_returns_403(
    client,
    add_account,
    auth_headers,
):
    """
    Verify that deactivated accounts cannot use valid access tokens.

    Authentication must check current account activation status
    rather than relying exclusively on token validity.
    """

    add_account("customer-1", active=False)

    response = client.get(
        "/who-am-i",
        headers=auth_headers("customer-1"),
    )

    assert response.status_code == 403


def test_role_comes_from_storage_not_from_the_token(
    client,
    add_account,
    auth_headers,
):
    """
    Verify that stored account roles take precedence over token roles.

    A token containing the administrator role must not grant
    administrative privileges to an account that is currently
    registered as a customer.
    """

    add_account("customer-1", role=CUSTOMER)

    # Generate a signed token containing a role that differs
    # from the account's actual stored role.
    headers = auth_headers(
        "customer-1",
        role=ADMIN,
    )

    response = client.get(
        "/who-am-i",
        headers=headers,
    )

    assert response.json()["role"] == CUSTOMER

    # The incorrect token role must not grant access to
    # endpoints reserved for owners and administrators.
    assert client.get(
        "/owner-or-admin",
        headers=headers,
    ).status_code == 403


# ============================================================
# Role-Based Authorization
# ============================================================

def test_require_role_allows_a_matching_role(
    client,
    add_account,
    auth_headers,
):
    """
    Verify that users with an allowed role can access an endpoint.
    """

    add_account("customer-1")

    response = client.get(
        "/customer-only",
        headers=auth_headers("customer-1"),
    )

    assert response.status_code == 200
    assert response.json()["role"] == CUSTOMER


def test_require_role_returns_403_for_a_different_role(
    client,
    add_account,
    auth_headers,
):
    """
    Verify that authenticated users with disallowed roles
    receive HTTP 403.

    Authentication establishes identity, but does not
    automatically authorize every application operation.
    """

    add_account("customer-1")

    response = client.get(
        "/owner-or-admin",
        headers=auth_headers("customer-1"),
    )

    assert response.status_code == 403
    assert response.json() == {
        "detail": "You do not have permission to perform this action"
    }


def test_require_role_without_a_token_returns_401_not_403(client):
    """
    Verify that authentication occurs before role authorization.

    Missing authentication credentials should produce HTTP 401
    rather than HTTP 403.
    """

    assert client.get("/customer-only").status_code == 401


def test_require_role_accepts_any_of_several_allowed_roles(
    client,
    add_account,
    auth_headers,
):
    """
    Verify that endpoints may permit multiple account roles.

    Both restaurant owners and administrators should be
    authorized when their roles appear in the allowed role
    collection.
    """

    add_account("owner-1", role=RESTAURANT_OWNER)
    add_account("admin-1", role=ADMIN)

    owner = client.get(
        "/owner-or-admin",
        headers=auth_headers("owner-1"),
    )

    admin = client.get(
        "/owner-or-admin",
        headers=auth_headers("admin-1"),
    )

    assert owner.status_code == 200
    assert admin.status_code == 200


# ============================================================
# Authentication Dependency Overrides
# ============================================================

def test_dependency_override_changes_who_the_caller_is(
    app,
    client,
):
    """
    Verify that authentication may be overridden during testing.

    The simulated identity must be recognized by both
    get_current_user and require_role.

    Overriding authentication must not bypass subsequent
    role-based authorization checks.
    """

    as_user(app, RESTAURANT_OWNER)

    assert client.get(
        "/who-am-i"
    ).json()["role"] == RESTAURANT_OWNER

    assert client.get(
        "/customer-only"
    ).status_code == 403
