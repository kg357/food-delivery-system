
"""
Repository functions for customer account data persistence.

The customer repository is responsible for:
    - Loading customer and staff account records.
    - Retrieving individual accounts by ID.
    - Retrieving individual accounts by email address.
    - Persisting account records to JSON storage.

The repository handles data access without performing password
hashing, business-level validation, authorization, or HTTP
request handling.

Every public function accepts an optional storage path,
allowing tests to use isolated JSON files without modifying
the application's development account data.

When no alternative path is supplied, the configured customer
storage path is resolved at the time of the operation.
"""


import json
from pathlib import Path

from app.core import config


# ============================================================
# Storage Path Resolution
# ============================================================

def _resolve(path: Path | None) -> Path:
    """
    Resolve the storage path used by the repository.

    Args:
        path: Optional alternative path to a customer JSON file.

    Returns:
        The supplied path if one is provided.
        Otherwise, the configured customer storage path.

    Resolving the configured path at runtime allows tests to
    temporarily replace the application's storage location.
    """

    return path if path is not None else config.CUSTOMERS_FILE


# ============================================================
# Customer Data Loading
# ============================================================

def load_customers(
    path: Path | None = None,
) -> list[dict]:
    """
    Load all customer and staff account records from JSON storage.

    Args:
        path: Optional alternative customer storage path.

    Returns:
        A list containing all stored account records.

        An empty list if the storage file does not exist.
    """

    file_path = _resolve(path)

    # Treat missing storage as an empty account collection,
    # allowing a fresh installation to register its first user.
    if not file_path.exists():
        return []

    with file_path.open(encoding="utf-8") as file:
        return json.load(file)


# ============================================================
# Customer Retrieval by ID
# ============================================================

def load_customer_by_id(
    customer_id: str,
    path: Path | None = None,
) -> dict | None:
    """
    Retrieve an account using its unique identifier.

    Args:
        customer_id: Unique identifier of the requested account.
        path: Optional alternative customer storage path.

    Returns:
        The matching account dictionary if one exists.
        None if no matching account is found.

    Despite the function name, this operation can retrieve
    accounts belonging to any supported role.
    """

    for customer in load_customers(path):
        if customer["id"] == customer_id:
            return customer

    return None


# ============================================================
# Customer Retrieval by Email
# ============================================================

def load_customer_by_email(
    email: str,
    path: Path | None = None,
) -> dict | None:
    """
    Retrieve an account using its registered email address.

    Args:
        email: Email address associated with the requested account.
        path: Optional alternative customer storage path.

    Returns:
        The matching account dictionary if one exists.
        None if no matching account is found.

    Incoming email addresses are normalized before comparison.
    Stored email addresses are expected to already be lowercase.
    """

    # Normalize the supplied email to prevent capitalization
    # or surrounding whitespace from affecting account lookup.
    wanted = email.strip().lower()

    for customer in load_customers(path):
        if customer["email"] == wanted:
            return customer

    return None


# ============================================================
# Customer Data Persistence
# ============================================================

def save_customers(
    customers: list[dict],
    path: Path | None = None,
) -> None:
    """
    Persist the complete collection of account records.

    Args:
        customers: List of customer and staff account dictionaries
            to be written to storage.
        path: Optional alternative customer storage path.

    This operation replaces the contents of the existing JSON
    file with the supplied collection.

    Account validation and password hashing must occur before
    records are passed to this function.
    """

    file_path = _resolve(path)

    # Indentation keeps the JSON storage file human-readable
    # during development and debugging.
    with file_path.open("w", encoding="utf-8") as file:
        json.dump(customers, file, indent=2)
