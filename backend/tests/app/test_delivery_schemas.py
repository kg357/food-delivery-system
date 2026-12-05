
"""
Tests for delivery management schemas.

These tests verify:
    - Delivery creation request validation.
    - Driver assignment request validation.
    - Delivery status update request validation.
    - Restrictions on client-controlled fields.
    - Delivery record validation.
    - Default delivery field values.
    - JSON-compatible timestamp serialization.

These tests exercise Pydantic schemas independently
of API routes, services, and persistent storage.

Business-level validation, including order eligibility,
driver eligibility, and permitted status transitions,
is tested separately in the delivery service tests.
"""


import json
from datetime import datetime

import pytest
from pydantic import ValidationError

from app.core.delivery_status import DELIVERY_STATUSES
from app.schemas.delivery import (
    Delivery,
    DeliveryCreate,
    DeliveryStatusUpdate,
    DriverAssignment,
)


# ============================================================
# Delivery Creation Requests
# ============================================================

def test_delivery_create_accepts_order_id():
    """
    Verify that a delivery creation request accepts
    an associated order identifier.
    """

    request = DeliveryCreate(
        order_id="order-1",
    )

    assert request.order_id == "order-1"


@pytest.mark.parametrize(
    "order_id",
    [
        "",
        " ",
        "\t",
        "\n",
        None,
        123,
    ],
)
def test_delivery_create_rejects_invalid_order_id(order_id):
    """
    Verify that invalid or blank order identifiers
    are rejected.
    """

    with pytest.raises(ValidationError):
        DeliveryCreate(order_id=order_id)


def test_delivery_create_requires_order_id():
    """
    Verify that the associated order identifier
    is required.
    """

    with pytest.raises(ValidationError):
        DeliveryCreate()


@pytest.mark.parametrize(
    "field, value",
    [
        ("id", "delivery-1"),
        ("driver_id", "driver-1"),
        ("status", "delivered"),
        ("created_at", "2026-01-01T10:00:00Z"),
        ("updated_at", "2026-01-01T10:00:00Z"),
        ("delivered_at", "2026-01-01T10:00:00Z"),
    ],
)
def test_delivery_create_rejects_managed_fields(
    field,
    value,
):
    """
    Verify that clients cannot supply fields managed
    by the delivery service.
    """

    body = {
        "order_id": "order-1",
        field: value,
    }

    with pytest.raises(ValidationError):
        DeliveryCreate(**body)


# ============================================================
# Driver Assignment Requests
# ============================================================

def test_driver_assignment_accepts_driver_id():
    """
    Verify that a driver assignment request accepts
    a driver identifier.
    """

    request = DriverAssignment(
        driver_id="driver-1",
    )

    assert request.driver_id == "driver-1"


@pytest.mark.parametrize(
    "driver_id",
    [
        "",
        " ",
        "\t",
        "\n",
        None,
        123,
    ],
)
def test_driver_assignment_rejects_invalid_driver_id(
    driver_id,
):
    """
    Verify that invalid or blank driver identifiers
    are rejected.
    """

    with pytest.raises(ValidationError):
        DriverAssignment(driver_id=driver_id)


def test_driver_assignment_requires_driver_id():
    """
    Verify that driver assignment requires an identifier.
    """

    with pytest.raises(ValidationError):
        DriverAssignment()


@pytest.mark.parametrize(
    "field, value",
    [
        ("id", "delivery-1"),
        ("order_id", "order-2"),
        ("status", "delivered"),
        ("updated_at", "2026-01-01T10:00:00Z"),
    ],
)
def test_driver_assignment_rejects_unrelated_fields(
    field,
    value,
):
    """
    Verify that driver assignment cannot modify
    unrelated delivery fields.
    """

    body = {
        "driver_id": "driver-1",
        field: value,
    }

    with pytest.raises(ValidationError):
        DriverAssignment(**body)


# ============================================================
# Delivery Status Update Requests
# ============================================================

@pytest.mark.parametrize(
    "status",
    DELIVERY_STATUSES,
)
def test_delivery_status_update_accepts_supported_status(
    status,
):
    """
    Verify that every supported delivery status is
    structurally valid.

    Status transition requirements are enforced by
    the service rather than the request schema.
    """

    request = DeliveryStatusUpdate(status=status)

    assert request.status == status


@pytest.mark.parametrize(
    "status",
    [
        "",
        "unknown",
        "Pending",
        "pending ",
        "ready",
        "placed",
        None,
        123,
    ],
)
def test_delivery_status_update_rejects_unsupported_status(
    status,
):
    """
    Verify that unsupported delivery statuses
    are rejected.
    """

    with pytest.raises(ValidationError):
        DeliveryStatusUpdate(status=status)


def test_delivery_status_update_requires_status():
    """
    Verify that status update requests require a status.
    """

    with pytest.raises(ValidationError):
        DeliveryStatusUpdate()


@pytest.mark.parametrize(
    "field, value",
    [
        ("id", "delivery-1"),
        ("order_id", "order-2"),
        ("driver_id", "driver-1"),
        ("delivered_at", "2026-01-01T10:00:00Z"),
    ],
)
def test_delivery_status_update_rejects_unrelated_fields(
    field,
    value,
):
    """
    Verify that status updates cannot directly modify
    unrelated delivery fields.
    """

    body = {
        "status": "out_for_delivery",
        field: value,
    }

    with pytest.raises(ValidationError):
        DeliveryStatusUpdate(**body)


# ============================================================
# Delivery Record Validation
# ============================================================

def test_delivery_accepts_complete_record(delivery_data):
    """
    Verify that a complete delivery record can be
    represented by the delivery schema.
    """

    record = delivery_data[1]

    delivery = Delivery(**record)

    assert delivery.id == record["id"]
    assert delivery.order_id == record["order_id"]
    assert delivery.driver_id == record["driver_id"]
    assert delivery.status == record["status"]

    assert isinstance(delivery.created_at, datetime)
    assert isinstance(delivery.updated_at, datetime)


def test_delivery_uses_default_values(delivery_data):
    """
    Verify that omitted optional fields receive
    their expected default values.

    New deliveries default to pending, without a
    driver or completion timestamp.
    """

    record = delivery_data[3]

    delivery = Delivery(
        id=record["id"],
        order_id=record["order_id"],
        created_at=record["created_at"],
        updated_at=record["updated_at"],
    )

    assert delivery.status == "pending"
    assert delivery.driver_id is None
    assert delivery.delivered_at is None


@pytest.mark.parametrize(
    "field",
    [
        "id",
        "order_id",
        "created_at",
        "updated_at",
    ],
)
def test_delivery_requires_record_fields(
    delivery_data,
    field,
):
    """
    Verify that required delivery record fields
    cannot be omitted.
    """

    record = delivery_data[3].copy()

    record.pop(field)

    with pytest.raises(ValidationError):
        Delivery(**record)


@pytest.mark.parametrize(
    "field",
    [
        "id",
        "order_id",
        "driver_id",
    ],
)
def test_delivery_rejects_empty_identifiers(
    delivery_data,
    field,
):
    """
    Verify that supplied delivery identifiers
    cannot be empty strings.
    """

    record = delivery_data[3].copy()

    record[field] = ""

    with pytest.raises(ValidationError):
        Delivery(**record)


def test_delivery_rejects_unsupported_status(delivery_data):
    """
    Verify that an invalid status cannot be used
    in a delivery record.
    """

    record = delivery_data[3].copy()

    record["status"] = "unknown"

    with pytest.raises(ValidationError):
        Delivery(**record)


@pytest.mark.parametrize(
    "field",
    [
        "created_at",
        "updated_at",
        "delivered_at",
    ],
)
def test_delivery_rejects_invalid_timestamps(
    delivery_data,
    field,
):
    """
    Verify that invalid timestamp strings are rejected.
    """

    record = delivery_data[3].copy()

    record[field] = "not-a-timestamp"

    with pytest.raises(ValidationError):
        Delivery(**record)


# ============================================================
# Delivery Record Serialization
# ============================================================

def test_delivery_serializes_to_json(delivery_data):
    """
    Verify that delivery records can be serialized
    into JSON-compatible dictionaries.

    Datetime fields must be converted into strings
    before they are passed to the repository.
    """

    delivery = Delivery(**delivery_data[2])

    record = delivery.model_dump(mode="json")

    assert isinstance(record["created_at"], str)
    assert isinstance(record["updated_at"], str)
    assert isinstance(record["delivered_at"], str)

    # Verify compatibility with the standard JSON encoder.
    serialized = json.dumps(record)

    restored = json.loads(serialized)

    assert restored == record


def test_delivery_serialization_preserves_record(delivery_data):
    """
    Verify that a serialized delivery can be reconstructed
    without losing its original information.
    """

    delivery = Delivery(**delivery_data[2])

    record = delivery.model_dump(mode="json")

    restored = Delivery(**record)

    assert restored == delivery
