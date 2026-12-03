
"""
Business logic for customer account management.

The customer service is responsible for:
    - Authorizing access to customer and staff accounts.
    - Registering new customer accounts.
    - Preventing duplicate email registrations.
    - Hashing passwords before persistent storage.
    - Retrieving account information.
    - Updating customer profiles.
    - Deactivating existing accounts.

Account access is restricted to the account's owner and
authenticated administrators.

Authorization checks occur before account retrieval to prevent
unauthorized users from determining whether a particular
account exists.

Persistent storage is delegated to the customer repository,
while password hashing is handled by the security utilities.
"""


from pathlib import Path

from fastapi import HTTPException

from app.core.identifiers import generate_customer_id
from app.core.roles import ADMIN, CUSTOMER
from app.core.security import hash_password
from app.repositories.customer_repository import (
    load_customer_by_email,
    load_customer_by_id,
    load_customers,
    save_customers,
)
from app.schemas.customer import (
    Customer,
    CustomerCreate,
    CustomerUpdate,
)


# ============================================================
# Customer Account Authorization
# ============================================================

def verify_customer_access(customer_id: str, user: dict) -> None:
    """
    Verify that the authenticated user may access an account.

    Args:
        customer_id: Identifier of the account being accessed.
        user: Authenticated user's account information, as
            returned by the authentication dependency.

    Raises:
        HTTPException:
            403 if the user is neither the account's owner
                nor an administrator.

    Administrators may access any account. Other authenticated
    users may access only their own accounts.

    This check is performed before account retrieval so
    unauthorized requests receive the same response regardless
    of whether the requested account exists.
    """

    if user["role"] == ADMIN or user["id"] == customer_id:
        return

    raise HTTPException(
        status_code=403,
        detail="You do not have permission to access this account.",
    )


# ============================================================
# Customer Registration
# ============================================================

def register_customer(
    data: CustomerCreate,
    path: Path | None = None,
) -> Customer:
    """
    Register and persist a new customer account.

    Args:
        data: Validated customer registration information.
        path: Optional alternative customer storage path.

    Returns:
        A Customer model representing the newly registered
        account, excluding its password hash.

    Raises:
        HTTPException:
            400 if the supplied email address is already
                associated with an existing account.

    Newly registered accounts receive a generated identifier,
    the customer role, and an active account status.

    Passwords are hashed before being written to storage.
    """

    # Prevent multiple accounts from sharing an email address.
    if load_customer_by_email(data.email, path) is not None:
        raise HTTPException(
            status_code=400,
            detail="An account with this email already exists.",
        )

    # Account identifiers, roles, and activation status are
    # assigned by the backend rather than by the client.
    record = {
        "id": generate_customer_id(),
        "name": data.name,
        "email": data.email,
        "address": data.address,
        "role": CUSTOMER,
        "active": True,
        "password_hash": hash_password(data.password),
    }

    # Preserve existing accounts when saving the new record.
    customers = load_customers(path)
    customers.append(record)
    save_customers(customers, path)

    # The response model excludes the stored password hash.
    return Customer(**record)


# ============================================================
# Customer Account Retrieval
# ============================================================

def get_customer(
    customer_id: str,
    user: dict,
    path: Path | None = None,
) -> Customer:
    """
    Retrieve an individual customer or staff account.

    Args:
        customer_id: Identifier of the requested account.
        user: Authenticated user's account information.
        path: Optional alternative customer storage path.

    Returns:
        A Customer model representing the requested account.

    Raises:
        HTTPException:
            403 if the user is not authorized to access
                the requested account.
            404 if the requested account does not exist.

    Authorization is checked before retrieving the account.
    """

    verify_customer_access(customer_id, user)

    record = load_customer_by_id(customer_id, path)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Customer not found.",
        )

    return Customer(**record)


# ============================================================
# Customer Profile Updates
# ============================================================

def update_customer(
    customer_id: str,
    data: CustomerUpdate,
    user: dict,
    path: Path | None = None,
) -> Customer:
    """
    Update an existing account's profile information.

    Args:
        customer_id: Identifier of the account being updated.
        data: Validated partial profile update.
        user: Authenticated user's account information.
        path: Optional alternative customer storage path.

    Returns:
        A Customer model representing the updated account.

    Raises:
        HTTPException:
            403 if the user is not authorized to modify
                the requested account.
            404 if the requested account does not exist.

    The update schema restricts modifications to the account's
    name and address. Omitted properties retain their existing
    values.
    """

    verify_customer_access(customer_id, user)

    customers = load_customers(path)

    # Include only fields explicitly supplied by the client,
    # preserving existing values for omitted fields.
    changes = data.model_dump(exclude_unset=True)

    for record in customers:
        if record["id"] == customer_id:

            # Apply the validated profile changes without
            # replacing unrelated account properties.
            record.update(changes)

            save_customers(customers, path)

            return Customer(**record)

    raise HTTPException(
        status_code=404,
        detail="Customer not found.",
    )


# ============================================================
# Customer Account Deactivation
# ============================================================

def deactivate_customer(
    customer_id: str,
    user: dict,
    path: Path | None = None,
) -> Customer:
    """
    Deactivate an existing account without deleting its record.

    Args:
        customer_id: Identifier of the account being deactivated.
        user: Authenticated user's account information.
        path: Optional alternative customer storage path.

    Returns:
        A Customer model representing the deactivated account.

    Raises:
        HTTPException:
            403 if the user is not authorized to deactivate
                the requested account.
            404 if the requested account does not exist.

    Account records are retained to preserve associations
    with existing orders and other historical information.

    Deactivating an already inactive account produces the
    same account state, making the operation idempotent
    with respect to account activation status.
    """

    verify_customer_access(customer_id, user)

    customers = load_customers(path)

    for record in customers:
        if record["id"] == customer_id:

            # Disable the account without removing its identity
            # or associations with existing application data.
            record["active"] = False

            save_customers(customers, path)

            return Customer(**record)

    raise HTTPException(
        status_code=404,
        detail="Customer not found.",
    )
