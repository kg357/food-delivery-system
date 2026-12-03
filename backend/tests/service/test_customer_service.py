
"""
Tests for the customer account service.

These tests verify:
    - Customer account creation.
    - Unique customer identifier generation.
    - Secure password persistence.
    - Protection of sensitive account information.
    - Rejection of duplicate email addresses.
    - Account ownership and administrator access rules.
    - Retrieval of existing customer accounts.
    - Handling nonexistent customer accounts.
    - Partial account updates.
    - Persistence of account modifications.
    - Account deactivation without record deletion.
    - Preservation of account data after unauthorized requests.

The actual customer service, repository, and security
utilities are used with isolated temporary JSON storage.

Service functions are invoked directly without submitting
HTTP requests through FastAPI.

Authentication contexts are constructed explicitly to
test customer-specific authorization independently of
token generation and authentication dependencies.
"""


import pytest
from fastapi import HTTPException

from app.core.security import verify_password
from app.repositories.customer_repository import load_customers
from app.schemas.customer import (
    CustomerCreate,
    CustomerUpdate,
)
from app.services.customer_service import (
    deactivate_customer,
    get_customer,
    register_customer,
    update_customer,
    verify_customer_access,
)


# ============================================================
# Test Constants
# ============================================================

EMAIL = "ana@example.com"
PASSWORD = "Password123"


# ============================================================
# Test Fixtures
# ============================================================

@pytest.fixture
def path(tmp_path):
    """
    Provide an initially nonexistent customer storage path.

    Unlike the shared customers_file fixture, this fixture
    does not initialize the JSON file before testing.

    This preserves coverage of customer registration when
    persistent account storage has not yet been created.

    Service functions receive the temporary path explicitly.
    """

    return tmp_path / "customers.json"


# ============================================================
# Test Utilities
# ============================================================

def new_customer(
    email=EMAIL,
    password=PASSWORD,
):
    """
    Construct valid customer registration information.

    Args:
        email: Email address assigned to the test customer.
        password: Plain-text registration password.

    Returns:
        A validated CustomerCreate model.

    Alternative email addresses allow multiple customers
    to be registered within the same test.
    """

    return CustomerCreate(
        name="Ana",
        email=email,
        password=password,
        address="1 Main St",
    )


def user(user_id, role="customer"):
    """
    Construct a simulated authentication context.

    Args:
        user_id: Identifier of the authenticated account.
        role: Role assigned to the authenticated account.

    Returns:
        A dictionary matching the expected authentication
        dependency contract.

    This utility does not generate a token or create
    an account in persistent storage.
    """

    return {
        "id": user_id,
        "role": role,
        "active": True,
    }


# ============================================================
# Customer Registration
# ============================================================

def test_register_creates_an_active_customer(path):
    """
    Verify that registration creates an active customer account.

    Newly registered accounts should receive a generated
    identifier and the default customer role.

    The returned public account model must not expose
    the supplied password or its stored hash.
    """

    customer = register_customer(
        new_customer(),
        path,
    )

    assert customer.role == "customer"
    assert customer.active is True
    assert customer.email == EMAIL
    assert isinstance(customer.id, str)

    # Verify that sensitive authentication information
    # is excluded from the public account model.
    public_data = customer.model_dump()

    assert "password" not in public_data
    assert "password_hash" not in public_data


def test_register_gives_each_customer_a_unique_id(path):
    """
    Verify that independently registered customer accounts
    receive different identifiers.
    """

    first = register_customer(
        new_customer("a@example.com"),
        path,
    )

    second = register_customer(
        new_customer("b@example.com"),
        path,
    )

    assert first.id != second.id


# ============================================================
# Customer Registration Persistence
# ============================================================

def test_register_stores_a_hash_not_the_password(path):
    """
    Verify that customer registration persists a valid
    password hash rather than the supplied password.

    The stored hash must differ from the original password
    while still allowing the security utility to verify it.
    """

    register_customer(
        new_customer(),
        path,
    )

    stored = load_customers(path)[0]

    assert stored["password_hash"] != PASSWORD

    assert verify_password(
        PASSWORD,
        stored["password_hash"],
    )

    assert "password" not in stored


# ============================================================
# Duplicate Customer Registration
# ============================================================

@pytest.mark.parametrize(
    "duplicate_email",
    [
        "ana@example.com",
        "ANA@Example.com",
    ],
    ids=[
        "exact-duplicate",
        "case-insensitive-duplicate",
    ],
)
def test_register_rejects_a_duplicate_email(
    path,
    duplicate_email,
):
    """
    Verify that duplicate email addresses are rejected.

    Email addresses are treated as case-insensitive
    account identifiers.

    Duplicate registration must produce HTTP 400 without
    modifying the existing account collection.
    """

    register_customer(
        new_customer(),
        path,
    )

    original = load_customers(path)

    with pytest.raises(HTTPException) as error:
        register_customer(
            new_customer(duplicate_email),
            path,
        )

    assert error.value.status_code == 400

    stored = load_customers(path)

    assert len(stored) == 1
    assert stored == original


# ============================================================
# Account Access Authorization
# ============================================================

def test_owner_may_access_their_own_account():
    """
    Verify that an account owner may access their own record.

    Matching authenticated and requested account identifiers
    should satisfy the ownership restriction.
    """

    verify_customer_access(
        "c1",
        user("c1"),
    )


def test_another_customer_may_not_access_the_account():
    """
    Verify that customers cannot access unrelated accounts.

    A mismatched account identifier without administrative
    privileges must produce HTTP 403.
    """

    with pytest.raises(HTTPException) as error:
        verify_customer_access(
            "c1",
            user("c2"),
        )

    assert error.value.status_code == 403


def test_admin_may_access_any_account():
    """
    Verify that administrators are exempt from ordinary
    account ownership restrictions.
    """

    verify_customer_access(
        "c1",
        user(
            "admin-1",
            role="admin",
        ),
    )


def test_access_is_checked_before_existence(path):
    """
    Verify that authorization precedes account retrieval.

    Unauthorized users must receive HTTP 403 even when
    the requested account does not exist.

    This prevents unauthorized account retrieval requests
    from distinguishing existing and nonexistent records.
    """

    with pytest.raises(HTTPException) as error:
        get_customer(
            "does-not-exist",
            user("c2"),
            path,
        )

    assert error.value.status_code == 403


# ============================================================
# Customer Account Retrieval
# ============================================================

def test_get_returns_own_account(path):
    """
    Verify that customers can retrieve their own account.

    The returned public account model should match
    the account originally created during registration.
    """

    created = register_customer(
        new_customer(),
        path,
    )

    result = get_customer(
        created.id,
        user(created.id),
        path,
    )

    assert result.name == "Ana"
    assert result == created


def test_get_missing_account_as_admin_returns_404(path):
    """
    Verify that retrieving a nonexistent account returns 404.

    An administrator is used to isolate missing-resource
    handling from ordinary account ownership restrictions.
    """

    with pytest.raises(HTTPException) as error:
        get_customer(
            "nope",
            user(
                "admin-1",
                role="admin",
            ),
            path,
        )

    assert error.value.status_code == 404


# ============================================================
# Customer Account Updates
# ============================================================

def test_update_changes_only_the_supplied_fields(path):
    """
    Verify that partial updates preserve omitted properties.

    Updating a customer's delivery address must not
    modify unrelated account information.

    The updated address must also be persisted to storage.
    """

    created = register_customer(
        new_customer(),
        path,
    )

    original = load_customers(path)[0]

    updated = update_customer(
        created.id,
        CustomerUpdate(
            address="9 New Rd",
        ),
        user(created.id),
        path,
    )

    assert updated.address == "9 New Rd"
    assert updated.name == "Ana"

    # Verify that only the requested property changed.
    expected = {
        **original,
        "address": "9 New Rd",
    }

    assert load_customers(path)[0] == expected


def test_update_missing_account_as_admin_returns_404(path):
    """
    Verify that nonexistent accounts cannot be updated.

    An authorized administrator requesting a missing
    account should receive HTTP 404.
    """

    with pytest.raises(HTTPException) as error:
        update_customer(
            "missing-customer",
            CustomerUpdate(name="Updated Name"),
            user(
                "admin-1",
                role="admin",
            ),
            path,
        )

    assert error.value.status_code == 404


# ============================================================
# Customer Account Update Authorization
# ============================================================

def test_update_by_another_customer_is_rejected_and_changes_nothing(
    path,
):
    """
    Verify that unauthorized account modifications fail.

    The authenticated user does not own the targeted account
    and does not possess administrative privileges.

    The request must produce HTTP 403 and preserve the
    complete original account record.
    """

    created = register_customer(
        new_customer(),
        path,
    )

    original = load_customers(path)

    with pytest.raises(HTTPException) as error:
        update_customer(
            created.id,
            CustomerUpdate(name="Hacked"),
            user("someone-else"),
            path,
        )

    assert error.value.status_code == 403
    assert load_customers(path) == original


def test_admin_can_update_another_account(path):
    """
    Verify that administrators may modify customer accounts.

    Administrative access permits account modifications
    even when the authenticated and requested identifiers
    differ.
    """

    created = register_customer(
        new_customer(),
        path,
    )

    updated = update_customer(
        created.id,
        CustomerUpdate(name="Updated Name"),
        user(
            "admin-1",
            role="admin",
        ),
        path,
    )

    assert updated.name == "Updated Name"
    assert updated.id == created.id

    stored = load_customers(path)[0]

    assert stored["name"] == "Updated Name"


# ============================================================
# Customer Account Deactivation
# ============================================================

def test_deactivate_keeps_the_record(path):
    """
    Verify that deactivation preserves the customer record.

    Deactivating an account should modify its activation
    status rather than permanently remove it.

    Retaining the account record preserves references
    from existing order records.
    """

    created = register_customer(
        new_customer(),
        path,
    )

    original = load_customers(path)[0]

    result = deactivate_customer(
        created.id,
        user(created.id),
        path,
    )

    assert result.active is False

    stored = load_customers(path)

    assert len(stored) == 1

    # Account deactivation should modify only the
    # account's activation status.
    assert stored[0] == {
        **original,
        "active": False,
    }


def test_deactivating_twice_is_harmless(path):
    """
    Verify that repeated service-level deactivation is safe.

    Deactivating an already inactive account must preserve
    its existing inactive state without deleting the record
    or introducing additional changes.

    This verifies service-level idempotence rather than
    continued API access using a deactivated account.
    """

    created = register_customer(
        new_customer(),
        path,
    )

    deactivate_customer(
        created.id,
        user(created.id),
        path,
    )

    original = load_customers(path)

    again = deactivate_customer(
        created.id,
        user(created.id),
        path,
    )

    assert again.active is False
    assert load_customers(path) == original


def test_deactivate_missing_account_as_admin_returns_404(path):
    """
    Verify that nonexistent accounts cannot be deactivated.

    An administrator requesting deactivation of a missing
    account should receive HTTP 404.
    """

    with pytest.raises(HTTPException) as error:
        deactivate_customer(
            "missing-customer",
            user(
                "admin-1",
                role="admin",
            ),
            path,
        )

    assert error.value.status_code == 404


# ============================================================
# Customer Account Deactivation Authorization
# ============================================================

def test_deactivate_by_another_customer_is_rejected(path):
    """
    Verify that customers cannot deactivate unrelated accounts.

    Unauthorized deactivation must produce HTTP 403
    without modifying the existing account record.
    """

    created = register_customer(
        new_customer(),
        path,
    )

    original = load_customers(path)

    with pytest.raises(HTTPException) as error:
        deactivate_customer(
            created.id,
            user("someone-else"),
            path,
        )

    assert error.value.status_code == 403

    stored = load_customers(path)

    assert stored[0]["active"] is True
    assert stored == original


def test_admin_can_deactivate_another_account(path):
    """
    Verify that administrators may deactivate customer accounts.

    Administrative privileges permit deactivation of
    accounts belonging to other users.

    The account record must remain in persistent storage.
    """

    created = register_customer(
        new_customer(),
        path,
    )

    result = deactivate_customer(
        created.id,
        user(
            "admin-1",
            role="admin",
        ),
        path,
    )

    assert result.active is False

    stored = load_customers(path)

    assert len(stored) == 1
    assert stored[0]["id"] == created.id
    assert stored[0]["active"] is False
