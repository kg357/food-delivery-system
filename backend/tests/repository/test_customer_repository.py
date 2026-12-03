
"""
Tests for the customer repository layer.

The customer repository is responsible for loading, saving,
and retrieving customer account records from JSON storage.

These tests verify:
    - Handling missing customer storage files.
    - Saving and retrieving customer account records.
    - Writing valid JSON to persistent storage.
    - Retrieving individual accounts by their identifiers.
    - Handling unknown customer identifiers.
    - Retrieving accounts by normalized email addresses.
    - Handling unknown email addresses.

All tests use temporary JSON files to avoid modifying
the application's development customer data.
"""


import json

from app.repositories.customer_repository import (
    load_customer_by_email,
    load_customer_by_id,
    load_customers,
    save_customers,
)


# ============================================================
# Sample Customer Data
# ============================================================

# Minimal customer records used to test repository behaviour.
# Complete account information is unnecessary because these
# tests operate directly on stored dictionaries rather than
# validated customer response models.
SAMPLE = [
    {
        "id": "c1",
        "email": "ana@example.com",
        "name": "Ana",
    },
    {
        "id": "c2",
        "email": "ben@example.com",
        "name": "Ben",
    },
]


# ============================================================
# Customer Data Loading and Persistence
# ============================================================

def test_missing_file_loads_as_empty_list(tmp_path):
    """
    Verify that a missing customer storage file returns an empty list.

    The repository should treat nonexistent customer storage
    as an empty account collection rather than raising a
    FileNotFoundError.
    """

    assert load_customers(tmp_path / "nope.json") == []


def test_save_then_load_returns_the_same_records(tmp_path):
    """
    Verify that saved customer records can be retrieved unchanged.

    Saving and subsequently loading the sample records should
    reproduce the original account collection without losing
    or modifying stored information.
    """

    path = tmp_path / "customers.json"

    save_customers(SAMPLE, path)

    assert load_customers(path) == SAMPLE


def test_saved_file_is_valid_json_on_disk(tmp_path):
    """
    Verify that customer records are written as valid JSON.

    The storage file is read and parsed directly rather than
    through the repository's loading function.

    This independently verifies that the expected records
    have been written to persistent JSON storage.
    """

    path = tmp_path / "customers.json"

    save_customers(SAMPLE, path)

    assert json.loads(
        path.read_text(encoding="utf-8")
    ) == SAMPLE


# ============================================================
# Customer Retrieval by Identifier
# ============================================================

def test_load_by_id_finds_the_record(tmp_path):
    """
    Verify that an account can be retrieved by its unique ID.

    The repository should return the customer associated with
    the supplied identifier rather than another stored record.
    """

    path = tmp_path / "customers.json"

    save_customers(SAMPLE, path)

    assert load_customer_by_id("c2", path)["name"] == "Ben"


def test_load_by_id_returns_none_when_missing(tmp_path):
    """
    Verify that an unknown customer identifier returns None.

    The repository does not raise an HTTP error when an account
    cannot be found. Missing-resource handling is delegated
    to the service layer.
    """

    path = tmp_path / "customers.json"

    save_customers(SAMPLE, path)

    assert load_customer_by_id("nobody", path) is None


# ============================================================
# Customer Retrieval by Email Address
# ============================================================

def test_load_by_email_is_case_insensitive(tmp_path):
    """
    Verify that email retrieval ignores capitalization and
    surrounding whitespace.

    An email address containing uppercase characters and
    leading or trailing spaces should identify the same
    account as its normalized stored value.

    Normalized email retrieval supports consistent account
    identification during authentication and registration.
    """

    path = tmp_path / "customers.json"

    save_customers(SAMPLE, path)

    # The supplied email intentionally differs in capitalization
    # and contains surrounding whitespace.
    assert load_customer_by_email(
        "  ANA@Example.com ",
        path,
    )["id"] == "c1"


def test_load_by_email_returns_none_when_missing(tmp_path):
    """
    Verify that an unregistered email address returns None.

    The repository should indicate that no matching account
    exists without raising a missing-resource exception.
    """

    path = tmp_path / "customers.json"

    save_customers(SAMPLE, path)

    assert load_customer_by_email(
        "zed@example.com",
        path,
    ) is None
