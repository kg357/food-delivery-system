
"""
Local development utility for provisioning driver accounts.

This script creates active driver accounts using the
application's existing account storage infrastructure.

Its responsibilities include:
    - Collecting driver account information.
    - Validating account information.
    - Preventing duplicate email registrations.
    - Generating unique account identifiers.
    - Hashing passwords before persistence.
    - Assigning the driver account role.

Passwords are entered interactively and are not displayed
in the terminal or stored as plain text.

This utility is intended for trusted local operators.

Run from the backend directory using:

    python -m scripts.create_driver

Stop the backend before running this utility to avoid
concurrent modifications to JSON account storage.
"""


from getpass import getpass

from pydantic import ValidationError

from app.core.exceptions import ResourceConflictError
from app.core.identifiers import generate_customer_id
from app.core.roles import DRIVER
from app.core.security import hash_password
from app.repositories.customer_repository import (
    load_customers,
    save_customers,
)
from app.schemas.customer import (
    Customer,
    CustomerCreate,
)


# ============================================================
# Driver Account Provisioning
# ============================================================

def create_driver_account(
    data: CustomerCreate,
) -> Customer:
    """
    Create and persist an active driver account.

    Args:
        data: Validated account registration information.

    Returns:
        A Customer model representing the created account,
        excluding its password hash.

    Raises:
        ResourceConflictError: If the supplied email
            address is already registered.

    The driver role and account activation status are
    assigned by the provisioning utility rather than
    supplied through user registration.
    """

    accounts = load_customers()

    # Prevent duplicate email registrations across
    # all existing account roles.
    if any(
        account["email"] == data.email
        for account in accounts
    ):
        raise ResourceConflictError(
            "An account with this email already exists"
        )

    account_id = generate_customer_id()

    # Ensure that the generated identifier does not
    # conflict with any existing account identifier.
    existing_ids = {
        account["id"]
        for account in accounts
    }

    while account_id in existing_ids:
        account_id = generate_customer_id()

    record = {
        "id": account_id,
        "name": data.name,
        "email": data.email,
        "address": data.address,
        "role": DRIVER,
        "active": True,
        "password_hash": hash_password(data.password),
    }

    # Validate the public account representation before
    # persisting the new account.
    driver = Customer(**record)

    accounts.append(record)

    save_customers(accounts)

    return driver


# ============================================================
# Interactive Account Information
# ============================================================

def collect_driver_information() -> CustomerCreate:
    """
    Collect and validate driver account information.

    Returns:
        Validated account registration information.

    Raises:
        ValueError: If the supplied passwords do not match.
        ValidationError: If the account information does
            not satisfy the registration requirements.

    Password entry uses getpass to prevent credentials
    from being displayed in the terminal.
    """

    name = input("Driver name: ")
    email = input("Email address: ")

    password = getpass("Password: ")
    confirmation = getpass("Confirm password: ")

    if password != confirmation:
        raise ValueError("Passwords do not match")

    return CustomerCreate(
        name=name,
        email=email,
        password=password,
    )


# ============================================================
# Script Entry Point
# ============================================================

def main() -> int:
    """
    Run the interactive driver provisioning utility.

    Returns:
        Zero when account creation succeeds.

        A nonzero exit code when account creation
        is unsuccessful.

    Validation errors are displayed without including
    submitted values, preventing accidental exposure
    of passwords.
    """

    print("\nDriver Account Provisioning")
    print("=" * 40)

    try:
        data = collect_driver_information()

        driver = create_driver_account(data)

    except ValidationError as error:
        print("\nInvalid account information:")

        # Do not print the complete Pydantic exception,
        # which may include submitted credential values.
        for issue in error.errors(
            include_input=False,
        ):
            field = ".".join(
                str(part)
                for part in issue["loc"]
            )

            print(
                f"  {field}: {issue['msg']}"
            )

        return 1

    except (
        ValueError,
        ResourceConflictError,
    ) as error:
        print(f"\nAccount creation failed: {error}")

        return 1

    except (KeyboardInterrupt, EOFError):
        print("\nAccount creation cancelled.")

        return 1

    except OSError:
        print("\nUnable to access account storage.")

        return 1

    print("\nDriver account created successfully.")
    print(f"ID: {driver.id}")
    print(f"Name: {driver.name}")
    print(f"Email: {driver.email}")
    print(f"Role: {driver.role}")
    print(f"Active: {driver.active}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
