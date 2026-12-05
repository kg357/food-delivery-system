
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
    - Coordinated delivery and order updates.
    - Recovery following unsuccessful persistence.
    - Preservation of unrelated delivery and order records.
    - Detection of unsuccessful recovery operations.

Tests use isolated JSON storage to prevent modifications
to application development data.

Business-level validation and authorization are tested
separately from repository operations.
"""


import json

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app.core.exceptions import (
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.core.persistence import storage_transaction
from app.repositories import delivery_repository
from app.repositories.delivery_repository import (
    create_delivery,
    load_active_delivery_by_order,
    load_deliveries,
    load_deliveries_by_driver,
    load_deliveries_by_order,
    load_delivery_by_id,
    save_deliveries,
    update_delivery,
    update_delivery_and_order,
)
from app.repositories.order_repository import (
    load_order_by_id,
    load_orders,
)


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


# ============================================================
# Coordinated Persistence Fixtures
# ============================================================

@pytest.fixture
def coordinated_records(
    populated_order_storage,
    populated_delivery_storage,
):
    """
    Prepare associated order and delivery records for
    coordinated persistence tests.

    The fixture uses Order 1 and its associated
    assigned delivery.

    Returns both original and proposed updated records
    alongside their isolated storage paths.

    Repository tests focus on persistence rather than
    business-level transition validation.
    """

    original_order = load_order_by_id(
        "order-1",
        path=populated_order_storage,
    )

    original_delivery = load_delivery_by_id(
        "delivery-2",
        path=populated_delivery_storage,
    )

    updated_order = {
        **original_order,
        "status": "out_for_delivery",
    }

    updated_delivery = {
        **original_delivery,
        "status": "out_for_delivery",
        "updated_at": "2026-12-04T20:00:00Z",
    }

    return {
        "order_path": populated_order_storage,
        "delivery_path": populated_delivery_storage,
        "original_order": original_order,
        "original_delivery": original_delivery,
        "updated_order": updated_order,
        "updated_delivery": updated_delivery,
    }


@pytest.fixture
def persist_coordinated_records(
    coordinated_records,
):
    """
    Provide a utility for persisting the prepared
    order and delivery updates.

    The utility uses the same shared synchronization
    mechanism required by production service operations.

    Optional replacement records allow individual tests
    to simulate different failure conditions.
    """

    records = coordinated_records

    def _persist(
        delivery=None,
        order=None,
        original_order=None,
    ):

        with storage_transaction():

            return update_delivery_and_order(
                delivery=(
                    records["updated_delivery"]
                    if delivery is None
                    else delivery
                ),
                order=(
                    records["updated_order"]
                    if order is None
                    else order
                ),
                original_order=(
                    records["original_order"]
                    if original_order is None
                    else original_order
                ),
                delivery_path=records["delivery_path"],
                order_path=records["order_path"],
            )

    return _persist


# ============================================================
# Successful Coordinated Persistence
# ============================================================

def test_update_delivery_and_order(
    coordinated_records,
    persist_coordinated_records,
):
    """
    Verify that coordinated persistence successfully
    updates both associated records.
    """

    records = coordinated_records

    result = persist_coordinated_records()

    assert result == records["updated_delivery"]

    assert load_order_by_id(
        records["original_order"]["id"],
        path=records["order_path"],
    ) == records["updated_order"]

    assert load_delivery_by_id(
        records["original_delivery"]["id"],
        path=records["delivery_path"],
    ) == records["updated_delivery"]


def test_coordinated_update_preserves_unrelated_orders(
    coordinated_records,
    persist_coordinated_records,
):
    """
    Verify that coordinated persistence modifies
    only the associated order.
    """

    records = coordinated_records

    before = load_orders(
        path=records["order_path"],
    )

    persist_coordinated_records()

    after = load_orders(
        path=records["order_path"],
    )

    expected = [
        records["updated_order"]
        if order["id"] == records["updated_order"]["id"]
        else order
        for order in before
    ]

    assert after == expected


def test_coordinated_update_preserves_unrelated_deliveries(
    coordinated_records,
    persist_coordinated_records,
):
    """
    Verify that coordinated persistence does not modify
    historical or unrelated delivery records.
    """

    records = coordinated_records

    before = load_deliveries(
        path=records["delivery_path"],
    )

    persist_coordinated_records()

    after = load_deliveries(
        path=records["delivery_path"],
    )

    expected = [
        records["updated_delivery"]
        if delivery["id"] == records["updated_delivery"]["id"]
        else delivery
        for delivery in before
    ]

    assert after == expected


# ============================================================
# Coordinated Persistence Validation
# ============================================================

def test_coordinated_update_rejects_unrelated_order(
    coordinated_records,
    persist_coordinated_records,
):
    """
    Verify that a delivery cannot be used to modify
    an unrelated order through coordinated persistence.
    """

    records = coordinated_records

    before_orders = load_orders(
        path=records["order_path"],
    )

    before_deliveries = load_deliveries(
        path=records["delivery_path"],
    )

    unrelated_order = {
        **records["updated_order"],
        "id": "order-2",
    }

    with pytest.raises(
        ValueError,
        match="Delivery and order associations do not match",
    ):
        persist_coordinated_records(
            order=unrelated_order,
        )

    assert load_orders(
        path=records["order_path"],
    ) == before_orders

    assert load_deliveries(
        path=records["delivery_path"],
    ) == before_deliveries


def test_coordinated_update_rejects_unrelated_original_order(
    coordinated_records,
    persist_coordinated_records,
):
    """
    Verify that recovery information cannot reference
    an unrelated order.
    """

    records = coordinated_records

    before_orders = load_orders(
        path=records["order_path"],
    )

    before_deliveries = load_deliveries(
        path=records["delivery_path"],
    )

    unrelated_original = {
        **records["original_order"],
        "id": "order-2",
    }

    with pytest.raises(
        ValueError,
        match="Delivery and order associations do not match",
    ):
        persist_coordinated_records(
            original_order=unrelated_original,
        )

    assert load_orders(
        path=records["order_path"],
    ) == before_orders

    assert load_deliveries(
        path=records["delivery_path"],
    ) == before_deliveries


def test_coordinated_update_order_not_found(
    coordinated_records,
    persist_coordinated_records,
):
    """
    Verify that coordinated persistence cannot update
    a delivery when its associated order is missing.
    """

    records = coordinated_records

    before_orders = load_orders(
        path=records["order_path"],
    )

    before_deliveries = load_deliveries(
        path=records["delivery_path"],
    )

    missing_original = {
        **records["original_order"],
        "id": "missing-order",
    }

    missing_updated = {
        **records["updated_order"],
        "id": "missing-order",
    }

    delivery = {
        **records["updated_delivery"],
        "order_id": "missing-order",
    }

    with pytest.raises(
        ResourceNotFoundError,
        match="Order not found",
    ):
        persist_coordinated_records(
            delivery=delivery,
            order=missing_updated,
            original_order=missing_original,
        )

    assert load_orders(
        path=records["order_path"],
    ) == before_orders

    assert load_deliveries(
        path=records["delivery_path"],
    ) == before_deliveries


def test_coordinated_update_delivery_not_found(
    coordinated_records,
    persist_coordinated_records,
):
    """
    Verify that a missing delivery causes the original
    order to be restored following an unsuccessful update.
    """

    records = coordinated_records

    before_orders = load_orders(
        path=records["order_path"],
    )

    before_deliveries = load_deliveries(
        path=records["delivery_path"],
    )

    missing_delivery = {
        **records["updated_delivery"],
        "id": "missing-delivery",
    }

    with pytest.raises(
        ResourceNotFoundError,
        match="Delivery not found",
    ):
        persist_coordinated_records(
            delivery=missing_delivery,
        )

    assert load_orders(
        path=records["order_path"],
    ) == before_orders

    assert load_deliveries(
        path=records["delivery_path"],
    ) == before_deliveries


# ============================================================
# Coordinated Persistence Failure Recovery
# ============================================================

def test_failed_order_write_preserves_both_resources(
    coordinated_records,
    persist_coordinated_records,
):
    """
    Verify that unsuccessful order persistence prevents
    the associated delivery from being modified.
    """

    records = coordinated_records

    before_orders = load_orders(
        path=records["order_path"],
    )

    before_deliveries = load_deliveries(
        path=records["delivery_path"],
    )

    invalid_order = {
        **records["updated_order"],
        "status": object(),
    }

    with pytest.raises(TypeError):
        persist_coordinated_records(
            order=invalid_order,
        )

    assert load_orders(
        path=records["order_path"],
    ) == before_orders

    assert load_deliveries(
        path=records["delivery_path"],
    ) == before_deliveries


def test_failed_delivery_serialization_restores_order(
    coordinated_records,
    persist_coordinated_records,
):
    """
    Verify that an unsuccessful delivery write restores
    the order that was previously updated.
    """

    records = coordinated_records

    before_orders = load_orders(
        path=records["order_path"],
    )

    before_deliveries = load_deliveries(
        path=records["delivery_path"],
    )

    invalid_delivery = {
        **records["updated_delivery"],
        "status": object(),
    }

    with pytest.raises(TypeError):
        persist_coordinated_records(
            delivery=invalid_delivery,
        )

    assert load_orders(
        path=records["order_path"],
    ) == before_orders

    assert load_deliveries(
        path=records["delivery_path"],
    ) == before_deliveries


def test_failed_delivery_write_restores_order(
    coordinated_records,
    persist_coordinated_records,
    monkeypatch,
):
    """
    Verify that a delivery persistence exception
    causes the original order to be restored.
    """

    records = coordinated_records

    before_orders = load_orders(
        path=records["order_path"],
    )

    before_deliveries = load_deliveries(
        path=records["delivery_path"],
    )

    def failed_delivery_update(
        delivery,
        path=None,
    ):

        # Confirm that the order update occurred
        # before the delivery write was attempted.
        assert load_order_by_id(
            records["original_order"]["id"],
            path=records["order_path"],
        ) == records["updated_order"]

        raise OSError(
            "Simulated delivery persistence failure"
        )

    monkeypatch.setattr(
        delivery_repository,
        "update_delivery",
        failed_delivery_update,
    )

    with pytest.raises(
        OSError,
        match="Simulated delivery persistence failure",
    ):
        persist_coordinated_records()

    assert load_orders(
        path=records["order_path"],
    ) == before_orders

    assert load_deliveries(
        path=records["delivery_path"],
    ) == before_deliveries


def test_failed_order_write_does_not_attempt_delivery_write(
    coordinated_records,
    persist_coordinated_records,
    monkeypatch,
):
    """
    Verify that delivery persistence is not attempted
    after the initial order write fails.
    """

    def failed_order_update(
        order,
        path=None,
    ):
        raise OSError(
            "Simulated order persistence failure"
        )

    def unexpected_delivery_update(
        delivery,
        path=None,
    ):
        pytest.fail(
            "Delivery update attempted after order failure"
        )

    monkeypatch.setattr(
        delivery_repository,
        "update_order",
        failed_order_update,
    )

    monkeypatch.setattr(
        delivery_repository,
        "update_delivery",
        unexpected_delivery_update,
    )

    with pytest.raises(
        OSError,
        match="Simulated order persistence failure",
    ):
        persist_coordinated_records()


# ============================================================
# Unsuccessful Recovery Detection
# ============================================================

def test_coordinated_update_reports_failed_recovery(
    coordinated_records,
    persist_coordinated_records,
    monkeypatch,
):
    """
    Verify that unsuccessful recovery raises an explicit
    runtime error.

    The initial order write succeeds, the delivery
    write fails, and the attempted order restoration
    also fails.

    The repository must not report successful recovery
    when the resources remain inconsistent.
    """

    records = coordinated_records

    original_update_order = (
        delivery_repository.update_order
    )

    attempts = []

    def simulated_order_update(
        order,
        path=None,
    ):

        attempts.append(order)

        if len(attempts) == 1:

            return original_update_order(
                order,
                path=path,
            )

        raise OSError(
            "Simulated recovery failure"
        )

    def failed_delivery_update(
        delivery,
        path=None,
    ):
        raise OSError(
            "Simulated delivery persistence failure"
        )

    monkeypatch.setattr(
        delivery_repository,
        "update_order",
        simulated_order_update,
    )

    monkeypatch.setattr(
        delivery_repository,
        "update_delivery",
        failed_delivery_update,
    )

    with pytest.raises(
        RuntimeError,
        match="Delivery update failed and order recovery was unsuccessful",
    ) as error:

        persist_coordinated_records()

    assert attempts == [
        records["updated_order"],
        records["original_order"],
    ]

    assert isinstance(
        error.value.__cause__,
        OSError,
    )

    # Recovery failed, so the updated order remains
    # persisted while the delivery remains unchanged.
    assert load_order_by_id(
        records["original_order"]["id"],
        path=records["order_path"],
    ) == records["updated_order"]

    assert load_delivery_by_id(
        records["original_delivery"]["id"],
        path=records["delivery_path"],
    ) == records["original_delivery"]


def test_coordinated_update_reports_missing_recovery_record(
    coordinated_records,
    persist_coordinated_records,
    monkeypatch,
):
    """
    Verify that an unsuccessful restoration returning
    None is treated as a recovery failure.
    """

    original_update_order = (
        delivery_repository.update_order
    )

    attempts = []

    def simulated_order_update(
        order,
        path=None,
    ):

        attempts.append(order)

        if len(attempts) == 1:

            return original_update_order(
                order,
                path=path,
            )

        return None

    def failed_delivery_update(
        delivery,
        path=None,
    ):
        raise OSError(
            "Simulated delivery persistence failure"
        )

    monkeypatch.setattr(
        delivery_repository,
        "update_order",
        simulated_order_update,
    )

    monkeypatch.setattr(
        delivery_repository,
        "update_delivery",
        failed_delivery_update,
    )

    with pytest.raises(
        RuntimeError,
        match="Delivery update failed and order recovery was unsuccessful",
    ):
        persist_coordinated_records()

    assert len(attempts) == 2
