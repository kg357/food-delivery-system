
"""
Tests for application identifier generation utilities.

These tests verify:
    - Restaurant identifiers are positive integers.
    - Restaurant identifiers do not conflict with existing IDs.
    - Restaurant identifier generation begins at 1.
    - Unused restaurant identifiers are reused when available.
    - Owner, customer, order, and cart identifiers are valid
      version 4 UUID strings.
    - Repeated UUID generation produces distinct identifiers.

Restaurant identifiers use sequential allocation based on
existing restaurant records.

Other application identifiers use randomly generated UUIDs.

These tests exercise the identifier utilities independently
of API routes, services, and persistent storage.
"""


from uuid import UUID

import pytest

from app.core.identifiers import (
    generate_cart_id,
    generate_customer_id,
    generate_order_id,
    generate_owner_id,
    generate_restaurant_id,
)


# ============================================================
# Restaurant Identifier Generation
# ============================================================

def test_generate_restaurant_id_unique():
    """
    Verify that generated restaurant identifiers do not
    conflict with existing restaurant records.

    When restaurants already use identifiers 1 and 2,
    the generated identifier must be a different integer.
    """

    existing_restaurants = [
        {
            "id": 1,
            "owner_id": "owner1",
            "name": "Restaurant A",
            "cuisine": "Italian",
            "rating": 4.5,
            "address": "123 Main St",
        },
        {
            "id": 2,
            "owner_id": "owner2",
            "name": "Restaurant B",
            "cuisine": "Chinese",
            "rating": 4.0,
            "address": "456 Elm St",
        },
    ]

    new_id = generate_restaurant_id(
        existing_restaurants
    )

    existing_ids = {
        restaurant["id"]
        for restaurant in existing_restaurants
    }

    assert new_id not in existing_ids
    assert isinstance(new_id, int)
    assert new_id > 0


def test_generate_restaurant_id_empty_list():
    """
    Verify that the first restaurant receives identifier 1.

    An empty restaurant collection contains no allocated
    identifiers, so allocation should begin at 1.
    """

    new_id = generate_restaurant_id([])

    assert new_id == 1


def test_generate_restaurant_id_reuses_available_id():
    """
    Verify that the smallest available identifier is selected.

    Restaurant identifiers 1, 3, and 4 are already allocated.

    Identifier 2 is the smallest unused positive integer
    and should therefore be assigned to the next restaurant.
    """

    existing_restaurants = [
        {"id": 1},
        {"id": 3},
        {"id": 4},
    ]

    new_id = generate_restaurant_id(
        existing_restaurants
    )

    assert new_id == 2


def test_generate_restaurant_id_handles_unordered_records():
    """
    Verify that identifier allocation does not depend on
    the ordering of existing restaurant records.
    """

    existing_restaurants = [
        {"id": 3},
        {"id": 1},
        {"id": 2},
    ]

    new_id = generate_restaurant_id(
        existing_restaurants
    )

    assert new_id == 4


# ============================================================
# UUID Identifier Generation
# ============================================================

@pytest.mark.parametrize(
    "generator",
    [
        generate_owner_id,
        generate_customer_id,
        generate_order_id,
        generate_cart_id,
    ],
    ids=[
        "owner",
        "customer",
        "order",
        "cart",
    ],
)
def test_generate_identifier_returns_uuid_string(generator):
    """
    Verify that UUID-based identifiers use the expected format.

    Each identifier generator should return a string
    containing a valid version 4 UUID.

    Parametrization applies the same identifier requirements
    to owners, customers, orders, and shopping carts.
    """

    identifier = generator()

    assert isinstance(identifier, str)

    # UUID construction verifies the identifier's format.
    parsed_identifier = UUID(identifier)

    assert parsed_identifier.version == 4


@pytest.mark.parametrize(
    "generator",
    [
        generate_owner_id,
        generate_customer_id,
        generate_order_id,
        generate_cart_id,
    ],
    ids=[
        "owner",
        "customer",
        "order",
        "cart",
    ],
)
def test_generate_identifiers_are_distinct(generator):
    """
    Verify that repeated identifier generation produces
    different identifiers.

    UUID-based identifiers should be independently
    generated rather than reused between calls.
    """

    first_id = generator()
    second_id = generator()

    assert first_id != second_id


def test_generate_owner_id_does_not_match_existing_ids():
    """
    Verify that a generated owner identifier differs from
    the identifiers in the existing sample owner collection.

    Owner identifier generation does not inspect persistent
    records. Instead, it relies on random UUID generation
    to make identifier collisions extremely unlikely.
    """

    existing_owners = [
        {
            "id": "owner1",
            "name": "Owner A",
        },
        {
            "id": "owner2",
            "name": "Owner B",
        },
    ]

    new_id = generate_owner_id()

    existing_ids = {
        owner["id"]
        for owner in existing_owners
    }

    assert new_id not in existing_ids
