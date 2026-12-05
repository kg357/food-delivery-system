
"""
Tests for the order repository layer.

The order repository is responsible for creating, saving,
and retrieving order records from JSON storage.

These tests verify:
    - Creating and persisting new orders.
    - Retrieving individual orders by their identifiers.
    - Handling unknown order identifiers.
    - Retrieving orders associated with a specific customer.
    - Handling empty customer order histories.
    - Updating existing order records.
    - Preserving unrelated order information.
    - Rejecting updates to nonexistent orders.
    - Synchronizing concurrent order modifications.
    - Preserving order storage following persistence errors.

All tests use temporary JSON files to avoid modifying
the application's development order data.

These tests verify data persistence and retrieval rather
than order schema validation, checkout calculations,
or user authorization.
"""


import json

import pytest

from app.repositories.order_repository import (
    create_order,
    load_order_by_id,
    load_orders,
    load_orders_by_customer,
    save_orders,
    update_order,
)
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier


# ============================================================
# Order Creation and Persistence
# ============================================================

def test_create_order_persists_order(tmp_path):
    """
    Verify that a newly created order is persisted to storage.

    The repository should append the supplied order to
    the stored order collection without modifying its
    properties.

    The resulting JSON file is read directly to verify
    that the complete order has been persisted.
    """

    test_file = tmp_path / "orders.json"

    # Initialize storage with an empty order collection.
    test_file.write_text("[]")

    order = {
        "id": "order-1",
        "customer_id": "customer-1",
        "restaurant_id": 2,
        "items": ["Pizza"],
        "subtotal": 20.0,
        "total": 25.0,
    }

    create_order(
        order=order,
        path=test_file,
    )

    # Read the JSON file directly to verify persistence
    # independently of the repository's loading functions.
    with test_file.open(encoding="utf-8") as file:
        saved_orders = json.load(file)

    # Exactly one order should have been created, and its
    # stored properties should match the supplied record.
    assert len(saved_orders) == 1
    assert saved_orders[0] == order


# ============================================================
# Individual Order Retrieval
# ============================================================

def test_load_order_by_id(tmp_path):
    """
    Verify that an existing order can be retrieved by its ID.

    A sample order is written directly to temporary storage.
    The repository should retrieve the complete order record
    associated with the supplied identifier.
    """

    test_file = tmp_path / "orders.json"

    order = {
        "id": "order-1",
        "customer_id": "customer-1",
        "restaurant_id": 2,
        "items": [],
        "subtotal": 10.0,
        "total": 10.0,
    }

    # Establish an existing order independently of the
    # repository's order creation function.
    test_file.write_text(
        json.dumps([order])
    )

    result = load_order_by_id(
        "order-1",
        test_file,
    )

    assert result == order


def test_load_order_by_id_returns_none_for_missing_order(tmp_path):
    """
    Verify that an unknown order identifier returns None.

    The repository should indicate that no matching order
    exists rather than raising a missing-resource exception.

    Interpretation of missing order records is delegated
    to the service layer.
    """

    test_file = tmp_path / "orders.json"

    test_file.write_text("[]")

    result = load_order_by_id(
        "missing",
        test_file,
    )

    assert result is None


# ============================================================
# Customer Order Retrieval
# ============================================================

def test_load_orders_by_customer(tmp_path):
    """
    Verify that order retrieval is restricted to one customer.

    Temporary storage contains orders associated with two
    different customers.

    Only the order belonging to the requested customer
    should be included in the returned collection.

    This test verifies customer-based filtering rather than
    authentication or authorization.
    """

    test_file = tmp_path / "orders.json"

    orders = [
        {
            "id": "order-1",
            "customer_id": "customer-1",
            "restaurant_id": 1,
            "items": [],
            "subtotal": 10.0,
            "total": 10.0,
        },
        {
            "id": "order-2",
            "customer_id": "customer-2",
            "restaurant_id": 2,
            "items": [],
            "subtotal": 20.0,
            "total": 20.0,
        },
    ]

    # Initialize storage with orders belonging to
    # different customers.
    test_file.write_text(
        json.dumps(orders)
    )

    result = load_orders_by_customer(
        "customer-1",
        test_file,
    )

    # Confirm that orders belonging to other customers
    # are excluded from the returned collection.
    assert len(result) == 1
    assert result[0]["id"] == "order-1"


def test_load_orders_by_customer_returns_empty_list(tmp_path):
    """
    Verify that an empty order collection returns an empty history.

    When persistent storage contains no orders, requesting
    a customer's order history should return an empty list
    rather than None or an exception.
    """

    test_file = tmp_path / "orders.json"

    test_file.write_text("[]")

    result = load_orders_by_customer(
        "unknown-customer",
        test_file,
    )

    assert result == []


# ============================================================
# Status Updates and Restaurant Orders
# ============================================================

def make_stored_order(order_id, restaurant_id=1, status="placed"):
    """
    Build a stored order record for the tests below.
    """

    return {
        "id": order_id,
        "customer_id": "customer-1",
        "restaurant_id": restaurant_id,
        "items": [],
        "subtotal": 10.0,
        "total": 10.0,
        "status": status,
    }


def write_stored_orders(path, orders):
    path.write_text(json.dumps(orders), encoding="utf-8")


def test_update_order_status_changes_only_the_status(tmp_path):
    from app.repositories.order_repository import update_order_status

    path = tmp_path / "orders.json"
    original = make_stored_order("order-1")
    write_stored_orders(path, [original, make_stored_order("order-2")])

    result = update_order_status("order-1", "confirmed", path=path)

    stored = json.loads(path.read_text(encoding="utf-8"))

    assert result["status"] == "confirmed"
    assert stored[0] == {**original, "status": "confirmed"}


def test_update_order_status_leaves_other_orders_alone(tmp_path):
    from app.repositories.order_repository import update_order_status

    path = tmp_path / "orders.json"
    other = make_stored_order("order-2")
    write_stored_orders(path, [make_stored_order("order-1"), other])

    update_order_status("order-1", "confirmed", path=path)

    stored = json.loads(path.read_text(encoding="utf-8"))

    assert stored[1] == other


def test_update_order_status_returns_none_for_missing_order(tmp_path):
    from app.repositories.order_repository import update_order_status

    path = tmp_path / "orders.json"
    write_stored_orders(path, [make_stored_order("order-1")])
    before = path.read_text(encoding="utf-8")

    assert update_order_status("nope", "confirmed", path=path) is None
    assert path.read_text(encoding="utf-8") == before


def test_load_orders_by_restaurant_returns_matching_orders(tmp_path):
    from app.repositories.order_repository import load_orders_by_restaurant

    path = tmp_path / "orders.json"
    write_stored_orders(
        path,
        [
            make_stored_order("order-1", restaurant_id=1),
            make_stored_order("order-2", restaurant_id=2),
            make_stored_order("order-3", restaurant_id=1),
        ],
    )

    orders = load_orders_by_restaurant(1, path=path)

    assert [order["id"] for order in orders] == ["order-1", "order-3"]


def test_load_orders_by_restaurant_returns_empty_list(tmp_path):
    from app.repositories.order_repository import load_orders_by_restaurant

    path = tmp_path / "orders.json"
    write_stored_orders(path, [make_stored_order("order-1")])

    assert load_orders_by_restaurant(99, path=path) == []



# ============================================================
# Order Updates
# ============================================================

def test_update_order(
    populated_order_storage,
):
    """
    Verify that an existing order can be updated
    and subsequently retrieved from persistent storage.
    """

    original = load_order_by_id(
        "order-1",
        path=populated_order_storage,
    )

    updated = {
        **original,
        "status": "out_for_delivery",
    }

    result = update_order(
        updated,
        path=populated_order_storage,
    )

    assert result == updated

    assert load_order_by_id(
        original["id"],
        path=populated_order_storage,
    ) == updated


def test_update_order_preserves_unrelated_records(
    populated_order_storage,
):
    """
    Verify that updating one order does not modify
    other orders in persistent storage.
    """

    original = load_orders(
        path=populated_order_storage,
    )

    updated = {
        **original[0],
        "status": "delivered",
    }

    update_order(
        updated,
        path=populated_order_storage,
    )

    stored = load_orders(
        path=populated_order_storage,
    )

    assert stored == [
        updated,
        *original[1:],
    ]


def test_update_order_not_found(
    populated_order_storage,
):
    """
    Verify that updating a nonexistent order returns
    None without creating a new order record.
    """

    original = load_orders(
        path=populated_order_storage,
    )

    missing = {
        **original[0],
        "id": "missing-order",
        "status": "delivered",
    }

    result = update_order(
        missing,
        path=populated_order_storage,
    )

    assert result is None

    assert load_orders(
        path=populated_order_storage,
    ) == original


def test_update_order_with_empty_storage(
    orders_file,
):
    """
    Verify that updating an order in empty storage
    does not implicitly create a new record.
    """

    result = update_order(
        {
            "id": "missing-order",
            "status": "ready",
        },
        path=orders_file,
    )

    assert result is None
    assert load_orders(path=orders_file) == []


def test_update_order_preserves_record_count(
    populated_order_storage,
):
    """
    Verify that repeated updates replace the original
    record rather than appending duplicate records.
    """

    original = load_orders(
        path=populated_order_storage,
    )

    order = original[0]

    for status in (
        "confirmed",
        "preparing",
        "ready",
        "out_for_delivery",
        "delivered",
    ):

        order = {
            **order,
            "status": status,
        }

        update_order(
            order,
            path=populated_order_storage,
        )

    stored = load_orders(
        path=populated_order_storage,
    )

    assert len(stored) == len(original)

    assert stored[0]["status"] == "delivered"


# ============================================================
# Order Persistence Failure Recovery
# ============================================================

def test_failed_order_update_preserves_original_records(
    populated_order_storage,
):
    """
    Verify that an unserializable order update does
    not corrupt or replace existing order storage.
    """

    original = load_orders(
        path=populated_order_storage,
    )

    invalid = {
        **original[0],
        "status": object(),
    }

    with pytest.raises(TypeError):
        update_order(
            invalid,
            path=populated_order_storage,
        )

    assert load_orders(
        path=populated_order_storage,
    ) == original


# ============================================================
# Concurrent Order Persistence
# ============================================================

def test_concurrent_order_creation_preserves_records(
    orders_file,
    order_data,
):
    """
    Verify that simultaneous order creation requests
    do not overwrite one another.
    """

    barrier = Barrier(2)

    def attempt_creation(order_id):

        record = {
            **order_data[0],
            "id": order_id,
        }

        barrier.wait(timeout=5)

        return create_order(
            record,
            path=orders_file,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:

        first = executor.submit(
            attempt_creation,
            "concurrent-order-1",
        )

        second = executor.submit(
            attempt_creation,
            "concurrent-order-2",
        )

        first.result(timeout=10)
        second.result(timeout=10)

    stored = load_orders(
        path=orders_file,
    )

    assert len(stored) == 2

    assert {
        order["id"]
        for order in stored
    } == {
        "concurrent-order-1",
        "concurrent-order-2",
    }


def test_concurrent_order_updates_preserve_changes(
    populated_order_storage,
):
    """
    Verify that simultaneous updates to different
    orders preserve both modifications.
    """

    original = load_orders(
        path=populated_order_storage,
    )

    first_order = {
        **original[0],
        "status": "out_for_delivery",
    }

    second_order = {
        **original[1],
        "status": "delivered",
    }

    barrier = Barrier(2)

    def attempt_update(record):

        barrier.wait(timeout=5)

        return update_order(
            record,
            path=populated_order_storage,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:

        first = executor.submit(
            attempt_update,
            first_order,
        )

        second = executor.submit(
            attempt_update,
            second_order,
        )

        assert first.result(timeout=10) == first_order
        assert second.result(timeout=10) == second_order

    stored = load_orders(
        path=populated_order_storage,
    )

    assert stored == [
        first_order,
        second_order,
        *original[2:],
    ]


def test_concurrent_order_creation_and_update(
    populated_order_storage,
    order_data,
):
    """
    Verify that creating a new order while updating
    an existing order preserves both operations.
    """

    original = load_orders(
        path=populated_order_storage,
    )

    updated = {
        **original[0],
        "status": "ready",
    }

    created = {
        **order_data[0],
        "id": "new-concurrent-order",
    }

    barrier = Barrier(2)

    def attempt_creation():

        barrier.wait(timeout=5)

        return create_order(
            created,
            path=populated_order_storage,
        )

    def attempt_update():

        barrier.wait(timeout=5)

        return update_order(
            updated,
            path=populated_order_storage,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:

        creation = executor.submit(
            attempt_creation
        )

        modification = executor.submit(
            attempt_update
        )

        assert creation.result(timeout=10) == created
        assert modification.result(timeout=10) == updated

    stored = load_orders(
        path=populated_order_storage,
    )

    assert stored == [
        updated,
        *original[1:],
        created,
    ]
