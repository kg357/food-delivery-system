
"""
Tests for delivery management business logic.

These tests verify:
    - Delivery creation for eligible orders.
    - Delivery identifier and timestamp generation.
    - Rejection of nonexistent and ineligible orders.
    - Prevention of duplicate active deliveries.
    - Creation following a historical cancelled delivery.
    - Staff authorization and restaurant ownership.
    - Preservation of associated order information.

Tests use isolated JSON storage without invoking HTTP
endpoints or modifying application development data.
"""


from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest

from app.core.exceptions import (
    InvalidOperationError,
    PermissionDeniedError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.repositories.delivery_repository import (
    load_deliveries,
    load_delivery_by_id,
    save_deliveries,
)
from app.repositories.order_repository import (
    load_orders,
    save_orders,
)
from app.services import delivery_service


# ============================================================
# Staff Account Fixtures
# ============================================================

@pytest.fixture
def admin_user():
    """
    Provide an authenticated administrator context.
    """

    return {
        "id": "admin-1",
        "role": "admin",
        "active": True,
    }


@pytest.fixture
def owner_user():
    """
    Provide an authenticated restaurant owner context.

    The account owns Restaurant 1 in the shared
    restaurant_data fixture.
    """

    return {
        "id": "owner1",
        "role": "restaurant_owner",
        "active": True,
    }


# ============================================================
# Successful Delivery Creation
# ============================================================

@pytest.mark.parametrize(
    "order_status",
    [
        "confirmed",
        "preparing",
        "ready",
    ],
)
def test_create_delivery_for_eligible_order(
    set_order_status,
    admin_user,
    order_status,
):
    """
    Verify that staff can create deliveries for orders
    in each supported eligible status.
    """

    set_order_status("order-1", order_status)

    delivery = delivery_service.create_delivery(
        order_id="order-1",
        user=admin_user,
    )

    assert delivery["order_id"] == "order-1"
    assert delivery["status"] == "pending"
    assert delivery["driver_id"] is None
    assert delivery["delivered_at"] is None

    assert load_deliveries() == [delivery]


def test_create_delivery_generates_uuid(
    set_order_status,
    admin_user,
):
    """
    Verify that newly created deliveries receive
    valid version 4 UUID identifiers.
    """

    set_order_status("order-1", "ready")

    delivery = delivery_service.create_delivery(
        order_id="order-1",
        user=admin_user,
    )

    identifier = UUID(delivery["id"])

    assert identifier.version == 4


def test_create_delivery_generates_distinct_ids(
    set_order_status,
    admin_user,
):
    """
    Verify that deliveries for different orders
    receive distinct identifiers.
    """

    set_order_status("order-1", "ready")
    set_order_status("order-2", "ready")

    first = delivery_service.create_delivery(
        order_id="order-1",
        user=admin_user,
    )

    second = delivery_service.create_delivery(
        order_id="order-2",
        user=admin_user,
    )

    assert first["id"] != second["id"]
    assert load_deliveries() == [first, second]


def test_create_delivery_generates_utc_timestamps(
    set_order_status,
    admin_user,
):
    """
    Verify that creation and initial modification
    timestamps are identical and use UTC.
    """

    set_order_status("order-1", "ready")

    delivery = delivery_service.create_delivery(
        order_id="order-1",
        user=admin_user,
    )

    created_at = datetime.fromisoformat(
        delivery["created_at"].replace(
            "Z",
            "+00:00",
        )
    )

    updated_at = datetime.fromisoformat(
        delivery["updated_at"].replace(
            "Z",
            "+00:00",
        )
    )

    assert created_at.utcoffset() == timedelta(0)
    assert updated_at == created_at


def test_create_delivery_preserves_order(
    delivery_service_storage,
    set_order_status,
    admin_user,
):
    """
    Verify that creating a delivery does not modify
    the associated order or unrelated order records.
    """

    set_order_status("order-1", "preparing")

    before = load_orders(
        path=delivery_service_storage,
    )

    delivery_service.create_delivery(
        order_id="order-1",
        user=admin_user,
    )

    after = load_orders(
        path=delivery_service_storage,
    )

    assert after == before


# ============================================================
# Order Eligibility
# ============================================================

def test_create_delivery_order_not_found(
    delivery_service_storage,
    admin_user,
):
    """
    Verify that deliveries cannot be created for
    nonexistent orders.
    """

    with pytest.raises(
        ResourceNotFoundError,
        match="Order not found",
    ):
        delivery_service.create_delivery(
            order_id="missing-order",
            user=admin_user,
        )

    assert load_deliveries() == []


@pytest.mark.parametrize(
    "order_status",
    [
        "placed",
        "out_for_delivery",
        "delivered",
        "cancelled",
        "unknown",
    ],
)
def test_create_delivery_rejects_ineligible_order(
    set_order_status,
    admin_user,
    order_status,
):
    """
    Verify that ineligible orders cannot receive
    newly created deliveries.
    """

    set_order_status("order-1", order_status)

    with pytest.raises(
        InvalidOperationError,
        match="Order is not eligible",
    ):
        delivery_service.create_delivery(
            order_id="order-1",
            user=admin_user,
        )

    assert load_deliveries() == []


def test_create_delivery_rejects_order_without_status(
    delivery_service_storage,
    admin_user,
):
    """
    Verify that historical orders without a stored status
    are treated as placed and therefore ineligible.
    """

    orders = load_orders(
        path=delivery_service_storage,
    )

    orders[0].pop("status", None)

    save_orders(
        orders,
        path=delivery_service_storage,
    )

    with pytest.raises(InvalidOperationError):
        delivery_service.create_delivery(
            order_id=orders[0]["id"],
            user=admin_user,
        )

    assert load_deliveries() == []


# ============================================================
# Duplicate Active Deliveries
# ============================================================

def test_create_delivery_rejects_duplicate_active_delivery(
    set_order_status,
    admin_user,
):
    """
    Verify that an order cannot receive more than
    one active delivery.
    """

    set_order_status("order-1", "ready")

    original = delivery_service.create_delivery(
        order_id="order-1",
        user=admin_user,
    )

    with pytest.raises(
        ResourceConflictError,
        match="Order already has an active delivery",
    ):
        delivery_service.create_delivery(
            order_id="order-1",
            user=admin_user,
        )

    assert load_deliveries() == [original]


@pytest.mark.parametrize(
    "delivery_status",
    [
        "pending",
        "assigned",
        "out_for_delivery",
    ],
)
def test_create_delivery_rejects_existing_active_status(
    set_order_status,
    admin_user,
    delivery_data,
    delivery_status,
):
    """
    Verify that every supported active delivery status
    prevents creation of another delivery for the order.
    """

    set_order_status("order-1", "ready")

    existing = {
        **delivery_data[1],
        "status": delivery_status,
    }

    save_deliveries([existing])

    with pytest.raises(ResourceConflictError):
        delivery_service.create_delivery(
            order_id="order-1",
            user=admin_user,
        )

    assert load_deliveries() == [existing]


def test_create_delivery_after_cancelled_delivery(
    set_order_status,
    admin_user,
    delivery_data,
):
    """
    Verify that a cancelled historical delivery does
    not prevent another delivery from being created
    for an eligible order.
    """

    set_order_status("order-1", "ready")

    cancelled = delivery_data[0]

    save_deliveries([cancelled])

    created = delivery_service.create_delivery(
        order_id="order-1",
        user=admin_user,
    )

    assert created["id"] != cancelled["id"]
    assert created["status"] == "pending"

    assert load_deliveries() == [
        cancelled,
        created,
    ]


# ============================================================
# Staff Authorization
# ============================================================

def test_restaurant_owner_can_create_delivery(
    set_order_status,
    owner_user,
):
    """
    Verify that a restaurant owner can create a
    delivery for an order associated with their restaurant.
    """

    set_order_status("order-1", "ready")

    delivery = delivery_service.create_delivery(
        order_id="order-1",
        user=owner_user,
    )

    assert delivery["order_id"] == "order-1"


def test_restaurant_owner_cannot_manage_other_restaurant(
    set_order_status,
    owner_user,
):
    """
    Verify that restaurant owners cannot create
    deliveries for another owner's restaurant.
    """

    set_order_status("order-2", "ready")

    with pytest.raises(PermissionDeniedError):
        delivery_service.create_delivery(
            order_id="order-2",
            user=owner_user,
        )

    assert load_deliveries() == []


@pytest.mark.parametrize(
    "role",
    [
        "customer",
        "driver",
        "unknown",
    ],
)
def test_unauthorized_role_cannot_create_delivery(
    set_order_status,
    role,
):
    """
    Verify that delivery creation is restricted
    to supported staff roles.
    """

    set_order_status("order-1", "ready")

    user = {
        "id": "unauthorized-1",
        "role": role,
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.create_delivery(
            order_id="order-1",
            user=user,
        )

    assert load_deliveries() == []


@pytest.mark.parametrize(
    "role",
    [
        "admin",
        "restaurant_owner",
    ],
)
def test_inactive_staff_cannot_create_delivery(
    set_order_status,
    role,
):
    """
    Verify that inactive staff accounts cannot
    create deliveries.
    """

    set_order_status("order-1", "ready")

    user = {
        "id": "owner1",
        "role": role,
        "active": False,
    }

    with pytest.raises(
        PermissionDeniedError,
        match="Account is inactive",
    ):
        delivery_service.create_delivery(
            order_id="order-1",
            user=user,
        )

    assert load_deliveries() == []


def test_unauthorized_user_rejected_before_order_lookup(
    delivery_service_storage,
    monkeypatch,
):
    """
    Verify that unauthorized users are rejected
    before the service attempts to retrieve an order.

    Unauthorized customers must not be able to use
    delivery creation to determine whether an order exists.
    """

    def unexpected_lookup(order_id):
        pytest.fail(
            "Order lookup occurred before authorization"
        )

    monkeypatch.setattr(
        delivery_service,
        "load_order_by_id",
        unexpected_lookup,
    )

    user = {
        "id": "customer-1",
        "role": "customer",
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.create_delivery(
            order_id="order-1",
            user=user,
        )



# ============================================================
# Successful Driver Assignment
# ============================================================

def test_assign_driver_to_pending_delivery(
    pending_delivery,
    driver_accounts,
    admin_user,
):
    """
    Verify that assigning an eligible driver changes a
    pending delivery to assigned.
    """

    driver_id = driver_accounts["active"]["id"]

    result = delivery_service.assign_driver(
        delivery_id=pending_delivery["id"],
        driver_id=driver_id,
        user=admin_user,
    )

    assert result["driver_id"] == driver_id
    assert result["status"] == "assigned"

    assert load_delivery_by_id(
        pending_delivery["id"]
    ) == result


def test_assign_driver_preserves_delivery_information(
    pending_delivery,
    driver_accounts,
    admin_user,
):
    """
    Verify that assignment does not modify unrelated
    delivery properties.
    """

    result = delivery_service.assign_driver(
        delivery_id=pending_delivery["id"],
        driver_id=driver_accounts["active"]["id"],
        user=admin_user,
    )

    for field in (
        "id",
        "order_id",
        "created_at",
        "delivered_at",
    ):
        assert result[field] == pending_delivery[field]


def test_assign_driver_updates_timestamp(
    pending_delivery,
    driver_accounts,
    admin_user,
):
    """
    Verify that driver assignment updates the delivery's
    modification timestamp.

    The updated timestamp must use UTC and must not
    precede the original modification timestamp.
    """

    result = delivery_service.assign_driver(
        delivery_id=pending_delivery["id"],
        driver_id=driver_accounts["active"]["id"],
        user=admin_user,
    )

    original = datetime.fromisoformat(
        pending_delivery["updated_at"].replace(
            "Z",
            "+00:00",
        )
    )

    updated = datetime.fromisoformat(
        result["updated_at"].replace(
            "Z",
            "+00:00",
        )
    )

    assert updated >= original
    assert updated.utcoffset() == timedelta(0)


def test_assign_driver_preserves_associated_order(
    pending_delivery,
    driver_accounts,
    admin_user,
    delivery_service_storage,
):
    """
    Verify that driver assignment does not modify
    the associated order or unrelated order records.
    """

    before = load_orders(
        path=delivery_service_storage,
    )

    delivery_service.assign_driver(
        delivery_id=pending_delivery["id"],
        driver_id=driver_accounts["active"]["id"],
        user=admin_user,
    )

    after = load_orders(
        path=delivery_service_storage,
    )

    assert after == before


# ============================================================
# Driver Reassignment
# ============================================================

def test_reassign_driver_before_dispatch(
    pending_delivery,
    driver_accounts,
    admin_user,
):
    """
    Verify that an assigned delivery can receive
    another eligible driver before dispatch.
    """

    first = delivery_service.assign_driver(
        delivery_id=pending_delivery["id"],
        driver_id=driver_accounts["active"]["id"],
        user=admin_user,
    )

    second = delivery_service.assign_driver(
        delivery_id=pending_delivery["id"],
        driver_id=driver_accounts["alternative"]["id"],
        user=admin_user,
    )

    assert first["driver_id"] != second["driver_id"]

    assert second["driver_id"] == (
        driver_accounts["alternative"]["id"]
    )

    assert second["status"] == "assigned"
    assert second["id"] == first["id"]

    assert load_deliveries() == [second]


def test_assign_same_driver_is_idempotent(
    pending_delivery,
    driver_accounts,
    admin_user,
):
    """
    Verify that assigning the existing driver again
    does not unnecessarily modify the delivery record.
    """

    driver_id = driver_accounts["active"]["id"]

    first = delivery_service.assign_driver(
        delivery_id=pending_delivery["id"],
        driver_id=driver_id,
        user=admin_user,
    )

    second = delivery_service.assign_driver(
        delivery_id=pending_delivery["id"],
        driver_id=driver_id,
        user=admin_user,
    )

    assert second == first
    assert load_deliveries() == [first]


def test_driver_can_receive_multiple_pending_assignments(
    pending_delivery,
    driver_accounts,
    admin_user,
    set_order_status,
):
    """
    Verify that an eligible driver may receive multiple
    deliveries that have not yet been dispatched.

    Restrictions on simultaneous dispatched deliveries
    are enforced during delivery status progression.
    """

    set_order_status("order-2", "ready")

    second_delivery = delivery_service.create_delivery(
        order_id="order-2",
        user=admin_user,
    )

    driver_id = driver_accounts["active"]["id"]

    for delivery in (
        pending_delivery,
        second_delivery,
    ):
        result = delivery_service.assign_driver(
            delivery_id=delivery["id"],
            driver_id=driver_id,
            user=admin_user,
        )

        assert result["driver_id"] == driver_id
        assert result["status"] == "assigned"

    assert len(load_deliveries()) == 2


# ============================================================
# Driver Eligibility
# ============================================================

def test_assign_driver_rejects_nonexistent_account(
    pending_delivery,
    driver_accounts,
    admin_user,
):
    """
    Verify that a nonexistent account cannot be
    assigned as a delivery driver.
    """

    with pytest.raises(
        ResourceNotFoundError,
        match="Driver not found",
    ):
        delivery_service.assign_driver(
            delivery_id=pending_delivery["id"],
            driver_id="missing-driver",
            user=admin_user,
        )

    assert load_deliveries() == [pending_delivery]


def test_assign_driver_rejects_inactive_driver(
    pending_delivery,
    driver_accounts,
    admin_user,
):
    """
    Verify that inactive driver accounts are ineligible
    for delivery assignment.
    """

    with pytest.raises(
        InvalidOperationError,
        match="Driver account is inactive",
    ):
        delivery_service.assign_driver(
            delivery_id=pending_delivery["id"],
            driver_id=driver_accounts["inactive"]["id"],
            user=admin_user,
        )

    assert load_deliveries() == [pending_delivery]


@pytest.mark.parametrize(
    "role",
    [
        "customer",
        "restaurant_owner",
        "admin",
        "unknown",
    ],
)
def test_assign_driver_rejects_non_driver_roles(
    pending_delivery,
    add_account,
    admin_user,
    role,
):
    """
    Verify that active accounts without the driver role
    cannot receive driver assignments.
    """

    account = add_account(
        account_id="ineligible-driver",
        role=role,
        active=True,
    )

    with pytest.raises(
        InvalidOperationError,
        match="Account does not have the driver role",
    ):
        delivery_service.assign_driver(
            delivery_id=pending_delivery["id"],
            driver_id=account["id"],
            user=admin_user,
        )

    assert load_deliveries() == [pending_delivery]


def test_invalid_reassignment_preserves_existing_driver(
    pending_delivery,
    driver_accounts,
    admin_user,
):
    """
    Verify that an unsuccessful reassignment does not
    remove the existing driver or modify the delivery.
    """

    original = delivery_service.assign_driver(
        delivery_id=pending_delivery["id"],
        driver_id=driver_accounts["active"]["id"],
        user=admin_user,
    )

    with pytest.raises(InvalidOperationError):
        delivery_service.assign_driver(
            delivery_id=pending_delivery["id"],
            driver_id=driver_accounts["inactive"]["id"],
            user=admin_user,
        )

    assert load_deliveries() == [original]


# ============================================================
# Delivery Eligibility
# ============================================================

def test_assign_driver_delivery_not_found(
    pending_delivery,
    driver_accounts,
    admin_user,
):
    """
    Verify that driver assignment requires an existing
    delivery record.
    """

    with pytest.raises(
        ResourceNotFoundError,
        match="Delivery not found",
    ):
        delivery_service.assign_driver(
            delivery_id="missing-delivery",
            driver_id=driver_accounts["active"]["id"],
            user=admin_user,
        )

    assert load_deliveries() == [pending_delivery]


@pytest.mark.parametrize(
    "delivery_status",
    [
        "out_for_delivery",
        "delivered",
        "cancelled",
    ],
)
def test_assign_driver_rejects_ineligible_delivery(
    pending_delivery,
    driver_accounts,
    admin_user,
    delivery_status,
):
    """
    Verify that dispatched and terminal deliveries
    cannot receive new driver assignments.
    """

    original = {
        **pending_delivery,
        "driver_id": driver_accounts["active"]["id"],
        "status": delivery_status,
    }

    if delivery_status == "delivered":
        original["delivered_at"] = (
            original["updated_at"]
        )

    save_deliveries([original])

    with pytest.raises(
        InvalidOperationError,
        match="Delivery is not eligible",
    ):
        delivery_service.assign_driver(
            delivery_id=original["id"],
            driver_id=driver_accounts["alternative"]["id"],
            user=admin_user,
        )

    assert load_deliveries() == [original]


@pytest.mark.parametrize(
    "order_status",
    [
        "placed",
        "cancelled",
        "delivered",
        "out_for_delivery",
    ],
)
def test_assign_driver_rejects_ineligible_order(
    pending_delivery,
    driver_accounts,
    admin_user,
    set_order_status,
    order_status,
):
    """
    Verify that the associated order must remain
    eligible when a driver assignment is attempted.
    """

    set_order_status(
        pending_delivery["order_id"],
        order_status,
    )

    with pytest.raises(
        InvalidOperationError,
        match="Order is not eligible",
    ):
        delivery_service.assign_driver(
            delivery_id=pending_delivery["id"],
            driver_id=driver_accounts["active"]["id"],
            user=admin_user,
        )

    assert load_deliveries() == [pending_delivery]


def test_assign_driver_requires_existing_order(
    pending_delivery,
    driver_accounts,
    admin_user,
    delivery_service_storage,
):
    """
    Verify that driver assignment is rejected when
    the associated order no longer exists.
    """

    orders = load_orders(
        path=delivery_service_storage,
    )

    orders = [
        order
        for order in orders
        if order["id"] != pending_delivery["order_id"]
    ]

    save_orders(
        orders,
        path=delivery_service_storage,
    )

    with pytest.raises(
        ResourceNotFoundError,
        match="Order not found",
    ):
        delivery_service.assign_driver(
            delivery_id=pending_delivery["id"],
            driver_id=driver_accounts["active"]["id"],
            user=admin_user,
        )

    assert load_deliveries() == [pending_delivery]


# ============================================================
# Driver Assignment Authorization
# ============================================================

def test_owner_can_assign_driver(
    pending_delivery,
    driver_accounts,
    owner_user,
):
    """
    Verify that a restaurant owner can assign drivers
    to deliveries associated with their own restaurant.
    """

    result = delivery_service.assign_driver(
        delivery_id=pending_delivery["id"],
        driver_id=driver_accounts["active"]["id"],
        user=owner_user,
    )

    assert result["status"] == "assigned"


def test_owner_cannot_assign_other_restaurant_delivery(
    pending_delivery,
    driver_accounts,
):
    """
    Verify that restaurant owners cannot modify deliveries
    belonging to another restaurant.
    """

    other_owner = {
        "id": "owner2",
        "role": "restaurant_owner",
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.assign_driver(
            delivery_id=pending_delivery["id"],
            driver_id=driver_accounts["active"]["id"],
            user=other_owner,
        )

    assert load_deliveries() == [pending_delivery]


@pytest.mark.parametrize(
    "role",
    [
        "customer",
        "driver",
        "unknown",
    ],
)
def test_unauthorized_role_cannot_assign_driver(
    pending_delivery,
    driver_accounts,
    role,
):
    """
    Verify that driver assignment is restricted
    to authorized staff accounts.
    """

    user = {
        "id": "unauthorized-1",
        "role": role,
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.assign_driver(
            delivery_id=pending_delivery["id"],
            driver_id=driver_accounts["active"]["id"],
            user=user,
        )

    assert load_deliveries() == [pending_delivery]


@pytest.mark.parametrize(
    "role",
    [
        "admin",
        "restaurant_owner",
    ],
)
def test_inactive_staff_cannot_assign_driver(
    pending_delivery,
    driver_accounts,
    role,
):
    """
    Verify that inactive staff accounts cannot
    assign drivers to deliveries.
    """

    user = {
        "id": "owner1",
        "role": role,
        "active": False,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.assign_driver(
            delivery_id=pending_delivery["id"],
            driver_id=driver_accounts["active"]["id"],
            user=user,
        )

    assert load_deliveries() == [pending_delivery]


# ============================================================
# Eligible Driver Retrieval
# ============================================================

def test_get_eligible_drivers(
    driver_accounts,
    admin_user,
):
    """
    Verify that only active accounts with the driver role
    are returned by driver discovery.
    """

    result = delivery_service.get_eligible_drivers(
        admin_user
    )

    assert result == [
        {
            "id": driver_accounts["active"]["id"],
            "name": driver_accounts["active"]["name"],
        },
        {
            "id": driver_accounts["alternative"]["id"],
            "name": driver_accounts["alternative"]["name"],
        },
    ]


def test_get_eligible_drivers_empty_collection(
    customers_file,
    admin_user,
):
    """
    Verify that an empty account collection produces
    an empty eligible driver collection.
    """

    result = delivery_service.get_eligible_drivers(
        admin_user
    )

    assert result == []


def test_get_eligible_drivers_without_eligible_accounts(
    add_account,
    admin_user,
):
    """
    Verify that no accounts are returned when all stored
    accounts are ineligible for driver assignment.
    """

    add_account(
        account_id="inactive-driver",
        role="driver",
        active=False,
    )

    add_account(
        account_id="customer-1",
        role="customer",
        active=True,
    )

    add_account(
        account_id="owner1",
        role="restaurant_owner",
        active=True,
    )

    result = delivery_service.get_eligible_drivers(
        admin_user
    )

    assert result == []


def test_get_eligible_drivers_sorts_by_name(
    add_account,
    admin_user,
):
    """
    Verify that drivers are sorted alphabetically
    without regard to capitalization.
    """

    add_account(
        account_id="driver-1",
        role="driver",
        name="Zachary",
    )

    add_account(
        account_id="driver-2",
        role="driver",
        name="alice",
    )

    add_account(
        account_id="driver-3",
        role="driver",
        name="Benjamin",
    )

    result = delivery_service.get_eligible_drivers(
        admin_user
    )

    assert [
        driver["name"]
        for driver in result
    ] == [
        "alice",
        "Benjamin",
        "Zachary",
    ]


def test_get_eligible_drivers_sorts_duplicate_names(
    add_account,
    admin_user,
):
    """
    Verify that identifiers provide deterministic
    ordering when drivers share a display name.
    """

    add_account(
        account_id="driver-2",
        role="driver",
        name="Alex",
    )

    add_account(
        account_id="driver-1",
        role="driver",
        name="Alex",
    )

    result = delivery_service.get_eligible_drivers(
        admin_user
    )

    assert [
        driver["id"]
        for driver in result
    ] == [
        "driver-1",
        "driver-2",
    ]


def test_get_eligible_drivers_excludes_private_information(
    driver_accounts,
    admin_user,
):
    """
    Verify that driver discovery exposes only the
    information required for driver selection.
    """

    result = delivery_service.get_eligible_drivers(
        admin_user
    )

    assert len(result) == 2

    for driver in result:
        assert set(driver) == {
            "id",
            "name",
        }


def test_assigned_driver_remains_eligible(
    pending_delivery,
    driver_accounts,
    admin_user,
):
    """
    Verify that existing assignments do not remove an
    otherwise eligible driver from driver discovery.

    Drivers may receive multiple queued assignments.
    """

    driver_id = driver_accounts["active"]["id"]

    delivery_service.assign_driver(
        delivery_id=pending_delivery["id"],
        driver_id=driver_id,
        user=admin_user,
    )

    result = delivery_service.get_eligible_drivers(
        admin_user
    )

    assert driver_id in {
        driver["id"]
        for driver in result
    }


# ============================================================
# Driver Discovery Authorization
# ============================================================

def test_restaurant_owner_can_retrieve_eligible_drivers(
    driver_accounts,
    owner_user,
):
    """
    Verify that restaurant owners can retrieve the
    shared collection of eligible drivers.
    """

    result = delivery_service.get_eligible_drivers(
        owner_user
    )

    assert len(result) == 2


@pytest.mark.parametrize(
    "role",
    [
        "customer",
        "driver",
        "unknown",
    ],
)
def test_unauthorized_role_cannot_retrieve_drivers(
    driver_accounts,
    role,
):
    """
    Verify that driver discovery is restricted to
    authorized staff accounts.
    """

    user = {
        "id": "unauthorized-1",
        "role": role,
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.get_eligible_drivers(user)


@pytest.mark.parametrize(
    "role",
    [
        "admin",
        "restaurant_owner",
    ],
)
def test_inactive_staff_cannot_retrieve_drivers(
    driver_accounts,
    role,
):
    """
    Verify that inactive staff cannot retrieve
    eligible driver information.
    """

    user = {
        "id": "inactive-staff",
        "role": role,
        "active": False,
    }

    with pytest.raises(
        PermissionDeniedError,
        match="Account is inactive",
    ):
        delivery_service.get_eligible_drivers(user)


def test_driver_discovery_authorizes_before_account_lookup(
    monkeypatch,
):
    """
    Verify that unauthorized users are rejected before
    the service retrieves stored account information.
    """

    def unexpected_lookup():
        pytest.fail(
            "Account lookup occurred before authorization"
        )

    monkeypatch.setattr(
        delivery_service,
        "load_customers",
        unexpected_lookup,
    )

    user = {
        "id": "customer-1",
        "role": "customer",
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.get_eligible_drivers(user)
