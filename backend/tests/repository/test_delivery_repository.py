
"""
Tests for delivery data persistence and retrieval.

These tests verify:
    - Loading and saving delivery records.
    - Handling missing and invalid storage files.
    - Creating new delivery records.
    - Preventing duplicate delivery identifiers.
    - Retrieving deliveries by identifier.
    - Retrieving deliveries associated with an order.
    - Distinguishing active and historical deliveries.
    - Retrieving deliveries assigned to a driver.
    - Updating existing delivery records.

Tests use isolated JSON storage to prevent modifications
to application development data.

Business-level validation and authorization are tested
separately from repository operations.
"""


import json

import pytest

from app.repositories.delivery_repository import (
    create_delivery,
    load_active_delivery_by_order,
    load_deliveries,
    load_deliveries_by_driver,
    load_deliveries_by_order,
    load_delivery_by_id,
    save_deliveries,
    update_delivery,
)

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.core.exceptions import ResourceConflictError


# ============================================================
# Delivery Data Loading
# ============================================================

def test_load_deliveries_empty_storage(deliveries_file):
    """
    Verify that empty delivery storage returns
    an empty collection.
    """

    assert load_deliveries() == []


def test_load_deliveries_missing_storage(tmp_path):
    """
    Verify that a missing delivery storage file
    is treated as an empty collection.
    """

    path = tmp_path / "missing_deliveries.json"

    assert load_deliveries(path) == []


def test_load_deliveries_populated_storage(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that all stored delivery records
    are retrieved without modification.
    """

    assert load_deliveries() == delivery_data


def test_load_deliveries_invalid_json(deliveries_file):
    """
    Verify that corrupted JSON storage raises
    a decoding error.

    Invalid storage must not be silently treated
    as an empty collection.
    """

    deliveries_file.write_text(
        "invalid JSON",
        encoding="utf-8",
    )

    with pytest.raises(json.JSONDecodeError):
        load_deliveries()


# ============================================================
# Delivery Data Persistence
# ============================================================

def test_save_deliveries(deliveries_file, delivery_data):
    """
    Verify that delivery records are persisted
    to the configured JSON file.
    """

    save_deliveries(delivery_data)

    stored = json.loads(
        deliveries_file.read_text(
            encoding="utf-8",
        )
    )

    assert stored == delivery_data


def test_save_deliveries_replaces_existing_records(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that saving a collection replaces
    the previous stored collection.
    """

    replacement = [delivery_data[0]]

    save_deliveries(replacement)

    assert load_deliveries() == replacement


def test_delivery_repository_accepts_explicit_storage_path(
    deliveries_file,
    tmp_path,
    delivery_data,
):
    """
    Verify that an explicit storage path takes
    precedence over the configured storage path.

    The configured delivery collection must
    remain unchanged.
    """

    alternative_path = (
        tmp_path / "alternative_deliveries.json"
    )

    save_deliveries(
        delivery_data,
        path=alternative_path,
    )

    assert load_deliveries(alternative_path) == delivery_data
    assert load_deliveries() == []


# ============================================================
# Delivery Creation
# ============================================================

def test_create_delivery_empty_storage(
    deliveries_file,
    delivery_data,
):
    """
    Verify that a new delivery can be persisted
    to an empty collection.
    """

    record = delivery_data[3]

    created = create_delivery(record)

    assert created == record
    assert load_deliveries() == [record]


def test_create_delivery_preserves_existing_records(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that creating a delivery preserves
    all existing delivery records.
    """

    record = {
        **delivery_data[3],
        "id": "delivery-5",
        "order_id": "order-4",
    }

    create_delivery(record)

    assert load_deliveries() == [
        *delivery_data,
        record,
    ]


def test_create_delivery_rejects_duplicate_id(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that an existing delivery identifier
    cannot be used for another record.

    Storage must remain unchanged when creation
    is rejected.
    """

    with pytest.raises(
        ValueError,
        match="Delivery ID already exists",
    ):
        create_delivery(delivery_data[0])

    assert load_deliveries() == delivery_data


@pytest.mark.parametrize(
    "status",
    [
        "pending",
        "assigned",
        "out_for_delivery",
    ],
)
def test_create_delivery_rejects_duplicate_active_order(
    deliveries_file,
    delivery_data,
    status,
):
    """
    Verify that the repository prevents multiple active
    deliveries from being associated with the same order.

    This constraint must be enforced independently of
    delivery service validation.
    """

    existing = {
        **delivery_data[1],
        "status": status,
    }

    create_delivery(existing)

    duplicate = {
        **delivery_data[3],
        "id": "delivery-5",
        "order_id": existing["order_id"],
        "status": "pending",
    }

    with pytest.raises(
        ResourceConflictError,
        match="Order already has an active delivery",
    ):
        create_delivery(duplicate)

    assert load_deliveries() == [existing]


def test_create_delivery_allows_historical_records(
    deliveries_file,
    delivery_data,
):
    """
    Verify that historical terminal deliveries do not
    violate the active delivery persistence constraint.

    Associated order eligibility is evaluated separately
    by the delivery service.
    """

    historical = delivery_data[0]

    create_delivery(historical)

    active = {
        **delivery_data[3],
        "id": "delivery-5",
        "order_id": historical["order_id"],
    }

    create_delivery(active)

    assert load_deliveries() == [
        historical,
        active,
    ]


# ============================================================
# Concurrent Delivery Creation
# ============================================================

def test_concurrent_creation_prevents_duplicate_deliveries(
    deliveries_file,
    delivery_data,
):
    """
    Verify that simultaneous creation attempts cannot
    persist multiple active deliveries for the same order.

    A synchronization barrier allows both worker threads
    to reach the creation operation before either proceeds.

    Exactly one creation attempt must succeed, while the
    other must encounter a resource conflict.
    """

    barrier = Barrier(2)

    def attempt_creation(delivery_id):
        record = {
            **delivery_data[3],
            "id": delivery_id,
            "order_id": "order-1",
        }

        barrier.wait(timeout=5)

        try:
            create_delivery(record)

            return "created"

        except ResourceConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(
            attempt_creation,
            "delivery-5",
        )

        second = executor.submit(
            attempt_creation,
            "delivery-6",
        )

        results = [
            first.result(timeout=10),
            second.result(timeout=10),
        ]

    assert sorted(results) == [
        "conflict",
        "created",
    ]

    stored = load_deliveries()

    assert len(stored) == 1
    assert stored[0]["order_id"] == "order-1"


def test_concurrent_creation_preserves_unrelated_deliveries(
    deliveries_file,
    delivery_data,
):
    """
    Verify that simultaneous creation requests for
    different orders do not overwrite one another.

    Both delivery records must be persisted successfully.
    """

    barrier = Barrier(2)

    def attempt_creation(identifier, order_id):
        record = {
            **delivery_data[3],
            "id": identifier,
            "order_id": order_id,
        }

        barrier.wait(timeout=5)

        return create_delivery(record)

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(
            attempt_creation,
            "delivery-5",
            "order-1",
        )

        second = executor.submit(
            attempt_creation,
            "delivery-6",
            "order-2",
        )

        first.result(timeout=10)
        second.result(timeout=10)

    stored = load_deliveries()

    assert len(stored) == 2

    assert {
        delivery["id"]
        for delivery in stored
    } == {
        "delivery-5",
        "delivery-6",
    }

    assert {
        delivery["order_id"]
        for delivery in stored
    } == {
        "order-1",
        "order-2",
    }



# ============================================================
# Individual Delivery Retrieval
# ============================================================

def test_load_delivery_by_id(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that an individual delivery can be
    retrieved using its unique identifier.
    """

    result = load_delivery_by_id("delivery-2")

    assert result == delivery_data[1]


def test_load_delivery_by_id_not_found(
    populated_delivery_storage,
):
    """
    Verify that retrieving a nonexistent delivery
    returns None.
    """

    assert load_delivery_by_id("missing") is None


# ============================================================
# Order Delivery Retrieval
# ============================================================

def test_load_deliveries_by_order(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that order-specific retrieval includes
    both active and historical deliveries.

    Deliveries associated with unrelated orders
    must be excluded.
    """

    result = load_deliveries_by_order("order-1")

    assert result == [
        delivery_data[0],
        delivery_data[1],
    ]


def test_load_deliveries_by_order_without_deliveries(
    populated_delivery_storage,
):
    """
    Verify that an order without associated
    deliveries returns an empty collection.
    """

    assert load_deliveries_by_order("order-4") == []


# ============================================================
# Active Delivery Retrieval
# ============================================================

def test_load_active_delivery_ignores_cancelled_records(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that historical cancelled records do not
    prevent retrieval of a currently active delivery.
    """

    result = load_active_delivery_by_order("order-1")

    assert result == delivery_data[1]


def test_load_active_delivery_ignores_completed_records(
    populated_delivery_storage,
):
    """
    Verify that completed deliveries are not
    classified as active.
    """

    assert load_active_delivery_by_order("order-2") is None


def test_load_active_delivery_accepts_pending_records(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that pending deliveries are considered
    active even without an assigned driver.
    """

    result = load_active_delivery_by_order("order-3")

    assert result == delivery_data[3]


@pytest.mark.parametrize(
    "status",
    [
        "pending",
        "assigned",
        "out_for_delivery",
    ],
)
def test_load_active_delivery_accepts_active_status(
    deliveries_file,
    delivery_data,
    status,
):
    """
    Verify that every supported active status is
    recognized during order-specific retrieval.
    """

    record = {
        **delivery_data[3],
        "status": status,
    }

    save_deliveries([record])

    assert load_active_delivery_by_order(
        record["order_id"]
    ) == record


@pytest.mark.parametrize(
    "status",
    [
        "cancelled",
        "delivered",
    ],
)
def test_load_active_delivery_rejects_terminal_status(
    deliveries_file,
    delivery_data,
    status,
):
    """
    Verify that terminal deliveries are excluded
    from active delivery retrieval.
    """

    record = {
        **delivery_data[3],
        "status": status,
    }

    save_deliveries([record])

    assert load_active_delivery_by_order(
        record["order_id"]
    ) is None


def test_load_active_delivery_without_deliveries(
    populated_delivery_storage,
):
    """
    Verify that orders without associated deliveries
    do not return an active delivery.
    """

    assert load_active_delivery_by_order("order-4") is None


# ============================================================
# Driver Delivery Retrieval
# ============================================================

def test_load_deliveries_by_driver(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that driver-specific retrieval returns
    only deliveries assigned to the requested driver.
    """

    result = load_deliveries_by_driver("driver-1")

    assert result == [delivery_data[1]]


def test_load_deliveries_by_driver_includes_completed_records(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that driver-specific retrieval includes
    historical completed deliveries.
    """

    result = load_deliveries_by_driver("driver-2")

    assert result == [delivery_data[2]]


def test_load_deliveries_by_driver_without_deliveries(
    populated_delivery_storage,
):
    """
    Verify that a driver without assigned deliveries
    returns an empty collection.
    """

    assert load_deliveries_by_driver("driver-3") == []


# ============================================================
# Delivery Updates
# ============================================================

def test_update_delivery(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that an existing delivery record
    can be updated and persisted.
    """

    updated = {
        **delivery_data[3],
        "driver_id": "driver-1",
        "status": "assigned",
        "updated_at": "2026-01-01T12:05:00Z",
    }

    result = update_delivery(updated)

    assert result == updated

    assert load_delivery_by_id(
        updated["id"]
    ) == updated


def test_update_delivery_preserves_other_records(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that updating one delivery does not
    modify unrelated delivery records.
    """

    updated = {
        **delivery_data[1],
        "status": "out_for_delivery",
        "updated_at": "2026-01-01T10:20:00Z",
    }

    update_delivery(updated)

    expected = delivery_data.copy()

    expected[1] = updated

    assert load_deliveries() == expected


def test_update_delivery_not_found(
    populated_delivery_storage,
    delivery_data,
):
    """
    Verify that updating a nonexistent delivery
    returns None without modifying storage.
    """

    updated = {
        **delivery_data[3],
        "id": "missing-delivery",
    }

    assert update_delivery(updated) is None

    assert load_deliveries() == delivery_data
