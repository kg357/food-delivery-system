
"""
Tests for local driver account provisioning.

These tests verify:
    - Successful driver account creation.
    - Unique account identifier generation.
    - Driver role assignment.
    - Default account activation.
    - Password hashing and verification.
    - Prevention of duplicate email registrations.
    - Preservation of existing account records.
    - Exclusion of passwords from returned account models.
    - Validation of interactive account information.

Tests use isolated JSON account storage to prevent
modifications to application development data.
"""


from uuid import UUID

import pytest
from pydantic import ValidationError

from app.core.exceptions import ResourceConflictError
from app.core.security import verify_password
from app.repositories.customer_repository import (
    load_customer_by_id,
    load_customers,
)
from app.schemas.customer import CustomerCreate
from scripts import create_driver


# ============================================================
# Sample Driver Information
# ============================================================

@pytest.fixture
def driver_registration():
    """
    Provide valid driver account registration information.
    """

    return CustomerCreate(
        name="Driver One",
        email="driver@example.com",
        password="Password123",
    )


# ============================================================
# Successful Driver Provisioning
# ============================================================

def test_create_driver_account(
    customers_file,
    driver_registration,
):
    """
    Verify that a valid driver account can be created
    and persisted using existing account storage.
    """

    driver = create_driver.create_driver_account(
        driver_registration
    )

    assert driver.name == driver_registration.name
    assert driver.email == driver_registration.email

    stored = load_customer_by_id(driver.id)

    assert stored is not None
    assert stored["id"] == driver.id
    assert stored["name"] == driver.name
    assert stored["email"] == driver.email

    assert len(load_customers()) == 1


def test_create_driver_assigns_correct_role(
    customers_file,
    driver_registration,
):
    """
    Verify that provisioned accounts receive the
    driver role rather than the customer role.
    """

    driver = create_driver.create_driver_account(
        driver_registration
    )

    assert driver.role == "driver"

    stored = load_customer_by_id(driver.id)

    assert stored["role"] == "driver"


def test_create_driver_account_is_active(
    customers_file,
    driver_registration,
):
    """
    Verify that newly provisioned driver accounts
    are active by default.
    """

    driver = create_driver.create_driver_account(
        driver_registration
    )

    assert driver.active is True

    stored = load_customer_by_id(driver.id)

    assert stored["active"] is True


# ============================================================
# Driver Identifier Generation
# ============================================================

def test_create_driver_generates_uuid(
    customers_file,
    driver_registration,
):
    """
    Verify that provisioned driver accounts receive
    valid version 4 UUID identifiers.
    """

    driver = create_driver.create_driver_account(
        driver_registration
    )

    identifier = UUID(driver.id)

    assert identifier.version == 4


def test_create_drivers_generate_distinct_ids(
    customers_file,
    driver_registration,
):
    """
    Verify that separately provisioned driver accounts
    receive distinct identifiers.
    """

    first = create_driver.create_driver_account(
        driver_registration
    )

    second = create_driver.create_driver_account(
        CustomerCreate(
            name="Driver Two",
            email="driver2@example.com",
            password="Password123",
        )
    )

    assert first.id != second.id
    assert len(load_customers()) == 2


def test_create_driver_handles_identifier_collision(
    add_account,
    driver_registration,
    monkeypatch,
):
    """
    Verify that an identifier collision does not
    overwrite an existing account.
    """

    existing = add_account(
        account_id="existing-account",
    )

    identifiers = iter([
        existing["id"],
        "new-driver-id",
    ])

    monkeypatch.setattr(
        create_driver,
        "generate_customer_id",
        lambda: next(identifiers),
    )

    driver = create_driver.create_driver_account(
        driver_registration
    )

    assert driver.id == "new-driver-id"

    assert load_customer_by_id(
        existing["id"]
    ) == existing

    assert len(load_customers()) == 2


# ============================================================
# Password Security
# ============================================================

def test_create_driver_hashes_password(
    customers_file,
    driver_registration,
):
    """
    Verify that driver passwords are hashed before
    persistent storage.
    """

    driver = create_driver.create_driver_account(
        driver_registration
    )

    stored = load_customer_by_id(driver.id)

    assert "password_hash" in stored
    assert "password" not in stored

    assert stored["password_hash"] != (
        driver_registration.password
    )

    assert verify_password(
        driver_registration.password,
        stored["password_hash"],
    )


def test_driver_response_excludes_credentials(
    customers_file,
    driver_registration,
):
    """
    Verify that returned account models do not
    expose passwords or password hashes.
    """

    driver = create_driver.create_driver_account(
        driver_registration
    )

    response = driver.model_dump()

    assert "password" not in response
    assert "password_hash" not in response


# ============================================================
# Duplicate Email Prevention
# ============================================================

@pytest.mark.parametrize(
    "role",
    [
        "customer",
        "restaurant_owner",
        "admin",
        "driver",
    ],
)
def test_create_driver_rejects_duplicate_email(
    add_account,
    driver_registration,
    role,
):
    """
    Verify that email uniqueness is enforced across
    all existing account roles.
    """

    existing = add_account(
        account_id="existing-account",
        email=driver_registration.email,
        role=role,
    )

    with pytest.raises(
        ResourceConflictError,
        match="An account with this email already exists",
    ):
        create_driver.create_driver_account(
            driver_registration
        )

    assert load_customers() == [existing]


def test_create_driver_rejects_normalized_duplicate_email(
    add_account,
):
    """
    Verify that email capitalization and surrounding
    whitespace cannot bypass duplicate email checks.
    """

    existing = add_account(
        account_id="existing-account",
        email="driver@example.com",
    )

    registration = CustomerCreate(
        name="Driver One",
        email=" DRIVER@EXAMPLE.COM ",
        password="Password123",
    )

    with pytest.raises(ResourceConflictError):
        create_driver.create_driver_account(
            registration
        )

    assert load_customers() == [existing]


# ============================================================
# Existing Account Preservation
# ============================================================

def test_create_driver_preserves_existing_accounts(
    add_account,
    driver_registration,
):
    """
    Verify that driver provisioning preserves existing
    customer and staff account records.
    """

    customer = add_account(
        account_id="customer-1",
        role="customer",
    )

    admin = add_account(
        account_id="admin-1",
        role="admin",
    )

    driver = create_driver.create_driver_account(
        driver_registration
    )

    stored = load_customers()

    assert len(stored) == 3

    assert load_customer_by_id(
        customer["id"]
    ) == customer

    assert load_customer_by_id(
        admin["id"]
    ) == admin

    assert load_customer_by_id(
        driver.id
    ) is not None


# ============================================================
# Interactive Account Information
# ============================================================

def test_collect_driver_information(monkeypatch):
    """
    Verify that interactive account information is
    collected and validated correctly.
    """

    inputs = iter([
        "Driver One",
        "DRIVER@EXAMPLE.COM",
    ])

    passwords = iter([
        "Password123",
        "Password123",
    ])

    monkeypatch.setattr(
        "builtins.input",
        lambda prompt: next(inputs),
    )

    monkeypatch.setattr(
        create_driver,
        "getpass",
        lambda prompt: next(passwords),
    )

    registration = (
        create_driver.collect_driver_information()
    )

    assert registration.name == "Driver One"
    assert registration.email == "driver@example.com"
    assert registration.password == "Password123"


def test_collect_driver_information_rejects_mismatch(
    monkeypatch,
):
    """
    Verify that mismatched password confirmation
    prevents driver account creation.
    """

    inputs = iter([
        "Driver One",
        "driver@example.com",
    ])

    passwords = iter([
        "Password123",
        "DifferentPassword123",
    ])

    monkeypatch.setattr(
        "builtins.input",
        lambda prompt: next(inputs),
    )

    monkeypatch.setattr(
        create_driver,
        "getpass",
        lambda prompt: next(passwords),
    )

    with pytest.raises(
        ValueError,
        match="Passwords do not match",
    ):
        create_driver.collect_driver_information()


@pytest.mark.parametrize(
    "name, email, password",
    [
        ("", "driver@example.com", "Password123"),
        ("Driver One", "invalid-email", "Password123"),
        ("Driver One", "driver@example.com", "short"),
    ],
)
def test_collect_driver_information_rejects_invalid_data(
    monkeypatch,
    name,
    email,
    password,
):
    """
    Verify that interactive provisioning enforces
    existing account registration requirements.
    """

    inputs = iter([
        name,
        email,
    ])

    monkeypatch.setattr(
        "builtins.input",
        lambda prompt: next(inputs),
    )

    monkeypatch.setattr(
        create_driver,
        "getpass",
        lambda prompt: password,
    )

    with pytest.raises(ValidationError):
        create_driver.collect_driver_information()
