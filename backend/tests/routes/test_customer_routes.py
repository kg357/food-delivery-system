
"""
Tests for the customer account API routes.

These tests verify:
    - Successful customer registration.
    - Protection of sensitive account information.
    - Secure password storage.
    - Rejection of duplicate email addresses.
    - Validation of customer registration requests.
    - Retrieval of individual customer accounts.
    - Modification of editable account properties.
    - Persistence of account modifications.
    - Account deactivation.
    - Customer ownership and administrator access restrictions.
    - Rejection of unauthorized account operations.

Tests use the actual application routes, authentication
dependencies, customer service, and repository functions.

Customer account storage is redirected to a temporary JSON
file to prevent modifications to development data.

Authentication lifecycle and token invalidation behaviour
are tested separately in test_auth_routes.py.
"""


import json

import pytest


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

def register(
    client,
    email="ana@example.com",
    **overrides,
):
    """
    Submit a customer registration request.

    Args:
        client: FastAPI test client.
        email: Email address assigned to the test account.
        **overrides: Alternative or additional request properties.

    Returns:
        The HTTP response produced by the registration endpoint.

    Default properties represent a valid registration request.

    Overrides allow individual tests to supply invalid values
    or protected properties without duplicating the complete
    registration request body.
    """

    body = {
        "name": "Ana",
        "email": email,
        "password": "Password123",
        "address": "1 Main St",
    }

    body.update(overrides)

    return client.post(
        "/customers/register",
        json=body,
    )


# ============================================================
# Customer Registration
# ============================================================

def test_register_returns_201_and_the_customer(client):
    """
    Verify that successful registration returns a customer account.

    The endpoint should return HTTP 201 and the expected
    public account information.

    Newly registered accounts must receive a generated
    identifier, the customer role, and active account status.

    Sensitive authentication information must not be included
    in the response.
    """

    response = register(client)

    assert response.status_code == 201

    body = response.json()

    assert body["name"] == "Ana"
    assert body["email"] == "ana@example.com"
    assert body["role"] == "customer"
    assert body["active"] is True
    assert isinstance(body["id"], str)

    # Neither the supplied password nor its stored hash
    # should be exposed through the public account response.
    assert "password" not in body
    assert "password_hash" not in body


# ============================================================
# Customer Account Persistence
# ============================================================

def test_register_stores_a_hash_in_the_file(
    client,
    customers_file,
):
    """
    Verify that registration stores a bcrypt password hash.

    The temporary customer file is inspected directly
    to ensure that the stored password hash differs from
    the supplied plain-text password and has the expected
    bcrypt prefix.

    Password hashing and verification are tested separately
    in the security and authentication service tests.
    """

    response = register(client)

    assert response.status_code == 201

    stored = json.loads(
        customers_file.read_text(encoding="utf-8")
    )[0]

    assert stored["password_hash"] != "Password123"
    assert stored["password_hash"].startswith("$2")


# ============================================================
# Duplicate Account Registration
# ============================================================

@pytest.mark.parametrize(
    "duplicate_email",
    [
        "ana@example.com",
        "ANA@example.com",
    ],
)
def test_register_duplicate_email_returns_400(
    client,
    duplicate_email,
):
    """
    Verify that registered email addresses cannot be reused.

    Duplicate registration must be rejected regardless of
    whether the supplied email capitalization matches the
    original account.

    Both exact and case-insensitive duplicates should
    produce HTTP 400.
    """

    original = register(
        client,
        email="ana@example.com",
    )

    assert original.status_code == 201

    response = register(
        client,
        email=duplicate_email,
    )

    assert response.status_code == 400


# ============================================================
# Customer Registration Validation
# ============================================================

@pytest.mark.parametrize(
    "overrides",
    [
        # Invalid required account properties.
        {"name": ""},
        {"email": "not-an-email"},

        # Invalid password lengths.
        {"password": "short"},
        {"password": "x" * 73},

        # Multibyte password exceeding bcrypt's byte limit.
        {"password": "é" * 40},

        # Protected server-managed account properties.
        {"role": "admin"},
        {"active": False},
        {"id": "chosen-by-client"},
    ],
)
def test_register_rejects_invalid_or_forbidden_input(
    client,
    overrides,
):
    """
    Verify that invalid registration requests return HTTP 422.

    Parametrization covers invalid names, email addresses,
    password lengths, and attempts to assign protected
    account properties.

    The multibyte password case verifies that the password
    size restriction accounts for encoded byte length
    rather than character count alone.
    """

    response = register(
        client,
        **overrides,
    )

    assert response.status_code == 422


def test_register_with_missing_field_returns_422(client):
    """
    Verify that registration requires all mandatory properties.

    The supplied request omits the required password field
    and must therefore fail request schema validation.
    """

    response = client.post(
        "/customers/register",
        json={
            "name": "Ana",
            "email": "ana@example.com",
        },
    )

    assert response.status_code == 422


# ============================================================
# Customer Account Retrieval
# ============================================================

def test_customer_can_read_their_own_account(
    client,
    auth_headers,
):
    """
    Verify that customers can retrieve their own account.

    The response should contain the same public account
    information returned during registration.
    """

    customer = register(client).json()

    response = client.get(
        f"/customers/{customer['id']}",
        headers=auth_headers(customer["id"]),
    )

    assert response.status_code == 200
    assert response.json() == customer


def test_admin_reading_a_missing_account_returns_404(
    client,
    add_account,
    auth_headers,
):
    """
    Verify that requesting a nonexistent account returns HTTP 404.

    An administrator is used because administrators are
    authorized to retrieve accounts other than their own.

    This isolates missing-resource handling from customer
    ownership restrictions.
    """

    add_account(
        "admin-1",
        role="admin",
    )

    response = client.get(
        "/customers/does-not-exist",
        headers=auth_headers(
            "admin-1",
            role="admin",
        ),
    )

    assert response.status_code == 404


# ============================================================
# Customer Account Retrieval Authorization
# ============================================================

def test_customer_cannot_read_another_account(
    client,
    auth_headers,
):
    """
    Verify that customers cannot retrieve another account.

    Two separate customers are registered.

    The second customer's authentication token must not
    authorize retrieval of the first customer's account.
    """

    first = register(
        client,
        email="a@example.com",
    ).json()

    second = register(
        client,
        email="b@example.com",
    ).json()

    response = client.get(
        f"/customers/{first['id']}",
        headers=auth_headers(second["id"]),
    )

    assert response.status_code == 403


def test_reading_without_a_token_returns_401(client):
    """
    Verify that account retrieval requires authentication.

    An existing account must not be publicly accessible
    without valid authentication credentials.
    """

    customer = register(client).json()

    response = client.get(
        f"/customers/{customer['id']}"
    )

    assert response.status_code == 401


def test_admin_can_read_any_account(
    client,
    add_account,
    auth_headers,
):
    """
    Verify that administrators can retrieve customer accounts.

    Unlike ordinary customers, administrators are permitted
    to retrieve accounts that do not belong to themselves.
    """

    customer = register(client).json()

    add_account(
        "admin-1",
        role="admin",
    )

    response = client.get(
        f"/customers/{customer['id']}",
        headers=auth_headers(
            "admin-1",
            role="admin",
        ),
    )

    assert response.status_code == 200


# ============================================================
# Customer Account Updates
# ============================================================

def test_customer_can_update_name_and_address(
    client,
    auth_headers,
):
    """
    Verify that customers can modify editable account properties.

    A valid update should return HTTP 200 and the
    newly supplied name and address.
    """

    customer = register(client).json()

    response = client.patch(
        f"/customers/{customer['id']}",
        json={
            "name": "Ana B",
            "address": "9 New Rd",
        },
        headers=auth_headers(customer["id"]),
    )

    assert response.status_code == 200
    assert response.json()["name"] == "Ana B"
    assert response.json()["address"] == "9 New Rd"


def test_partial_update_leaves_other_fields_alone(
    client,
    auth_headers,
):
    """
    Verify that partial updates preserve omitted properties.

    Updating only the customer's address must not modify
    the account's existing name or email address.
    """

    customer = register(client).json()

    response = client.patch(
        f"/customers/{customer['id']}",
        json={"address": "9 New Rd"},
        headers=auth_headers(customer["id"]),
    )

    assert response.status_code == 200

    assert response.json()["address"] == "9 New Rd"
    assert response.json()["name"] == "Ana"
    assert response.json()["email"] == "ana@example.com"


def test_update_is_saved_in_the_file(
    client,
    customers_file,
    auth_headers,
):
    """
    Verify that customer account updates are persisted.

    The temporary JSON file is inspected directly to confirm
    that the requested name modification was saved rather
    than only returned in the HTTP response.
    """

    customer = register(client).json()

    response = client.patch(
        f"/customers/{customer['id']}",
        json={"name": "Ana B"},
        headers=auth_headers(customer["id"]),
    )

    assert response.status_code == 200

    stored = json.loads(
        customers_file.read_text(encoding="utf-8")
    )[0]

    assert stored["name"] == "Ana B"


# ============================================================
# Customer Account Update Validation
# ============================================================

@pytest.mark.parametrize(
    "body",
    [
        # Protected account properties.
        {"role": "admin"},
        {"active": False},
        {"email": "new@example.com"},
        {"password": "NewPassword123"},

        # Invalid editable property values.
        {"name": None},
        {"name": ""},
    ],
)
def test_update_rejects_protected_or_invalid_fields(
    client,
    auth_headers,
    body,
):
    """
    Verify that invalid account updates return HTTP 422.

    Clients must not be permitted to modify protected
    account properties through the general update endpoint.

    Editable properties must also satisfy their schema
    validation requirements.
    """

    customer = register(client).json()

    response = client.patch(
        f"/customers/{customer['id']}",
        json=body,
        headers=auth_headers(customer["id"]),
    )

    assert response.status_code == 422


# ============================================================
# Customer Account Update Authorization
# ============================================================

def test_customer_cannot_update_another_account(
    client,
    auth_headers,
):
    """
    Verify that customers cannot modify another account.

    An unauthorized update must return HTTP 403 and
    preserve the targeted account's original information.
    """

    first = register(
        client,
        email="a@example.com",
    ).json()

    second = register(
        client,
        email="b@example.com",
    ).json()

    response = client.patch(
        f"/customers/{first['id']}",
        json={"name": "Hacked"},
        headers=auth_headers(second["id"]),
    )

    assert response.status_code == 403

    # Retrieve the targeted account using its owner's
    # credentials to verify that the modification failed.
    check = client.get(
        f"/customers/{first['id']}",
        headers=auth_headers(first["id"]),
    )

    assert check.status_code == 200
    assert check.json()["name"] == "Ana"


def test_update_without_a_token_returns_401(client):
    """
    Verify that customer account updates require authentication.
    """

    customer = register(client).json()

    response = client.patch(
        f"/customers/{customer['id']}",
        json={"name": "X"},
    )

    assert response.status_code == 401


# ============================================================
# Customer Account Deactivation
# ============================================================

def test_customer_can_deactivate_their_own_account(
    client,
    customers_file,
    auth_headers,
):
    """
    Verify that customers can deactivate their own accounts.

    Deactivation should return HTTP 200 and mark the
    associated account as inactive.

    The account record must remain in persistent storage
    rather than being permanently deleted.
    """

    customer = register(client).json()

    response = client.post(
        f"/customers/{customer['id']}/deactivate",
        headers=auth_headers(customer["id"]),
    )

    assert response.status_code == 200
    assert response.json()["active"] is False

    # Confirm that deactivation preserves the original
    # account record while modifying its activation status.
    stored = json.loads(
        customers_file.read_text(encoding="utf-8")
    )

    assert len(stored) == 1
    assert stored[0]["active"] is False


# ============================================================
# Customer Account Deactivation Authorization
# ============================================================

def test_customer_cannot_deactivate_another_account(
    client,
    auth_headers,
):
    """
    Verify that customers cannot deactivate another account.

    An authentication token associated with a different
    customer must not authorize account deactivation.
    """

    first = register(
        client,
        email="a@example.com",
    ).json()

    second = register(
        client,
        email="b@example.com",
    ).json()

    response = client.post(
        f"/customers/{first['id']}/deactivate",
        headers=auth_headers(second["id"]),
    )

    assert response.status_code == 403
