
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
    - Verifying delivery retrieval authorization.
    - Verifying customer order ownership.
    - Retrieving deliveries associated with an order.
    - Individual delivery retrieval.
    - Order-specific delivery retrieval.
    - Customer ownership validation.
    - Restaurant ownership validation during retrieval.
    - Historical delivery retrieval.
    - Chronological delivery ordering.
    - Validating delivery status transitions.
    - Dispatching eligible deliveries.
    - Validating driver eligibility and availability.
    - Completing dispatched deliveries.
    - Cancelling deliveries before dispatch.
    - Synchronizing associated order statuses.
    - Recording delivery completion timestamps.
    - Enforcing status update authorization.
    - Recovering from coordinated persistence failures.

Tests use isolated JSON storage without invoking HTTP
endpoints or modifying application development data.
"""


from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import UUID

import pytest

from app.core.exceptions import (
    InvalidOperationError,
    PermissionDeniedError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.repositories import delivery_repository
from app.repositories.delivery_repository import (
    create_delivery as persist_delivery,
    delivery_transaction,
    load_active_delivery_by_order,
    load_deliveries_by_order,
    load_delivery_by_id,
    load_deliveries,
    load_delivery_by_id,
    save_deliveries,
    update_delivery,
)
from app.repositories.order_repository import (
    load_order_by_id,
    load_orders,
    save_orders,
)
from app.services import delivery_service
from app.core.roles import (
    ADMIN,
    CUSTOMER,
    DRIVER,
    RESTAURANT_OWNER,
)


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
# Delivery Retrieval Authorization
# ============================================================

def require_delivery_reader(user: dict) -> None:
    """
    Verify that an account may retrieve delivery information.

    Args:
        user: Authenticated account information.

    Raises:
        PermissionDeniedError: If the account is inactive
            or does not have an authorized retrieval role.

    Customers, restaurant owners, and administrators may
    retrieve delivery information.

    Resource-specific ownership requirements are verified
    separately using the associated order.
    """

    if not user.get("active", False):
        raise PermissionDeniedError(
            "Account is inactive"
        )

    if user.get("role") not in (
        CUSTOMER,
        RESTAURANT_OWNER,
        ADMIN,
    ):
        raise PermissionDeniedError(
            "You do not have permission to access deliveries"
        )


def require_order_delivery_access(
    order: dict,
    user: dict,
) -> None:
    """
    Verify that a user may retrieve an order's deliveries.

    Args:
        order: Associated order record.
        user: Authenticated account information.

    Raises:
        PermissionDeniedError: If the user does not have
            permission to retrieve the associated deliveries.

    Customers may retrieve deliveries associated with
    their own orders.

    Restaurant owners may retrieve deliveries associated
    with restaurants that they own.

    Administrators may retrieve deliveries associated
    with any order.
    """

    require_delivery_reader(user)

    if user["role"] == CUSTOMER:

        # Customer ownership is determined through the
        # associated order rather than the delivery record.
        if order["customer_id"] != user["id"]:
            raise PermissionDeniedError(
                "You do not have permission to access "
                "deliveries for this order"
            )

        return

    # Reuse staff authorization and restaurant ownership
    # requirements for administrator and owner access.
    require_order_management_access(
        order,
        user,
    )


# ============================================================
# Authorized Delivery Retrieval
# ============================================================

def get_delivery_details(
    delivery_id: str,
    user: dict,
) -> dict:
    """
    Retrieve a delivery accessible to the requesting user.

    Args:
        delivery_id: Identifier of the requested delivery.
        user: Authenticated account information.

    Returns:
        The requested delivery dictionary.

    Raises:
        PermissionDeniedError: If the user does not have
            permission to retrieve the delivery.
        ResourceNotFoundError: If the delivery or its
            associated order does not exist.

    General account authorization occurs before resource
    retrieval.

    Resource-specific authorization is determined using
    the delivery's associated order.
    """

    require_delivery_reader(user)

    with delivery_transaction():
        delivery = get_delivery(delivery_id)

        order = get_delivery_order(
            delivery["order_id"]
        )

        require_order_delivery_access(
            order,
            user,
        )

        return delivery


# ============================================================
# Order Delivery Retrieval
# ============================================================

def get_order_deliveries(
    order_id: str,
    user: dict,
) -> list[dict]:
    """
    Retrieve all deliveries associated with an accessible order.

    Args:
        order_id: Identifier of the associated order.
        user: Authenticated account information.

    Returns:
        A collection of delivery dictionaries associated
        with the requested order.

        An empty collection if the order does not have
        any associated deliveries.

    Raises:
        PermissionDeniedError: If the user does not have
            permission to retrieve the order's deliveries.
        ResourceNotFoundError: If the order does not exist.

    Both active and historical deliveries are included.

    Records are returned from newest to oldest according
    to their creation timestamps.

    Authorization is verified before retrieving the
    associated delivery collection.
    """

    require_delivery_reader(user)

    with delivery_transaction():
        order = get_delivery_order(order_id)

        require_order_delivery_access(
            order,
            user,
        )

        deliveries = load_deliveries_by_order(
            order_id
        )

        # Parse stored timestamps before sorting so that
        # equivalent UTC representations and timezone
        # offsets are ordered chronologically.
        return sorted(
            deliveries,
            key=lambda delivery: (
                Delivery(**delivery).created_at,
                delivery["id"],
            ),
            reverse=True,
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


# ============================================================
# Internal Delivery Retrieval
# ============================================================

def test_get_delivery(
    retrieval_storage,
    delivery_data,
):
    """
    Verify that the internal delivery retrieval function
    returns the requested delivery record.
    """

    expected = delivery_data[1]

    result = delivery_service.get_delivery(
        expected["id"]
    )

    assert result == expected


def test_get_delivery_not_found(
    retrieval_storage,
):
    """
    Verify that retrieving a nonexistent delivery raises
    a resource not found exception.
    """

    with pytest.raises(
        ResourceNotFoundError,
        match="Delivery not found",
    ):
        delivery_service.get_delivery(
            "missing-delivery"
        )


# ============================================================
# Authorized Individual Delivery Retrieval
# ============================================================

def test_admin_can_retrieve_all_deliveries(
    retrieval_storage,
    delivery_data,
    admin_user,
):
    """
    Verify that administrators can retrieve deliveries
    associated with any customer or restaurant.
    """

    for expected in delivery_data:

        result = delivery_service.get_delivery_details(
            delivery_id=expected["id"],
            user=admin_user,
        )

        assert result == expected


def test_customer_can_retrieve_own_delivery(
    retrieval_storage,
    delivery_data,
):
    """
    Verify that customers can retrieve deliveries
    associated with their own orders.
    """

    user = {
        "id": "customer-1",
        "role": "customer",
        "active": True,
    }

    expected = delivery_data[1]

    result = delivery_service.get_delivery_details(
        delivery_id=expected["id"],
        user=user,
    )

    assert result == expected


def test_customer_can_retrieve_historical_delivery(
    retrieval_storage,
    delivery_data,
):
    """
    Verify that customers retain access to historical
    deliveries associated with their own orders.
    """

    user = {
        "id": "customer-1",
        "role": "customer",
        "active": True,
    }

    expected = delivery_data[0]

    result = delivery_service.get_delivery_details(
        delivery_id=expected["id"],
        user=user,
    )

    assert result == expected
    assert result["status"] == "cancelled"


def test_owner_can_retrieve_restaurant_delivery(
    retrieval_storage,
    delivery_data,
    owner_user,
):
    """
    Verify that restaurant owners can retrieve deliveries
    associated with restaurants that they own.
    """

    expected = delivery_data[1]

    result = delivery_service.get_delivery_details(
        delivery_id=expected["id"],
        user=owner_user,
    )

    assert result == expected


def test_delivery_retrieval_preserves_storage(
    retrieval_storage,
    delivery_data,
    admin_user,
):
    """
    Verify that retrieving delivery information does
    not modify stored delivery records.
    """

    before = load_deliveries()

    for delivery in delivery_data:
        delivery_service.get_delivery_details(
            delivery_id=delivery["id"],
            user=admin_user,
        )

    assert load_deliveries() == before


def test_delivery_details_not_found(
    retrieval_storage,
    admin_user,
):
    """
    Verify that authorized retrieval of a nonexistent
    delivery raises a resource not found exception.
    """

    with pytest.raises(
        ResourceNotFoundError,
        match="Delivery not found",
    ):
        delivery_service.get_delivery_details(
            delivery_id="missing-delivery",
            user=admin_user,
        )


def test_delivery_details_requires_associated_order(
    retrieval_storage,
    delivery_service_storage,
    delivery_data,
    admin_user,
):
    """
    Verify that an orphaned delivery cannot be retrieved
    when its associated order no longer exists.
    """

    expected = delivery_data[1]

    orders = load_orders(
        path=delivery_service_storage,
    )

    remaining = [
        order
        for order in orders
        if order["id"] != expected["order_id"]
    ]

    save_orders(
        remaining,
        path=delivery_service_storage,
    )

    with pytest.raises(
        ResourceNotFoundError,
        match="Order not found",
    ):
        delivery_service.get_delivery_details(
            delivery_id=expected["id"],
            user=admin_user,
        )


# ============================================================
# Individual Delivery Retrieval Authorization
# ============================================================

def test_customer_cannot_retrieve_other_customer_delivery(
    retrieval_storage,
    delivery_data,
):
    """
    Verify that customers cannot retrieve deliveries
    associated with another customer's order.
    """

    user = {
        "id": "customer-2",
        "role": "customer",
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.get_delivery_details(
            delivery_id=delivery_data[1]["id"],
            user=user,
        )


def test_owner_cannot_retrieve_other_restaurant_delivery(
    retrieval_storage,
    delivery_data,
    owner_user,
):
    """
    Verify that restaurant owners cannot retrieve
    deliveries associated with unrelated restaurants.
    """

    with pytest.raises(PermissionDeniedError):
        delivery_service.get_delivery_details(
            delivery_id=delivery_data[2]["id"],
            user=owner_user,
        )


@pytest.mark.parametrize(
    "role",
    [
        "driver",
        "unknown",
    ],
)
def test_unauthorized_role_cannot_retrieve_delivery(
    retrieval_storage,
    delivery_data,
    role,
):
    """
    Verify that unsupported account roles cannot
    retrieve delivery information.
    """

    user = {
        "id": "unauthorized-1",
        "role": role,
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.get_delivery_details(
            delivery_id=delivery_data[1]["id"],
            user=user,
        )


@pytest.mark.parametrize(
    "role",
    [
        "customer",
        "restaurant_owner",
        "admin",
    ],
)
def test_inactive_account_cannot_retrieve_delivery(
    retrieval_storage,
    delivery_data,
    role,
):
    """
    Verify that inactive accounts cannot retrieve
    deliveries regardless of their assigned role.
    """

    user = {
        "id": "inactive-user",
        "role": role,
        "active": False,
    }

    with pytest.raises(
        PermissionDeniedError,
        match="Account is inactive",
    ):
        delivery_service.get_delivery_details(
            delivery_id=delivery_data[1]["id"],
            user=user,
        )


def test_delivery_retrieval_authorizes_before_lookup(
    monkeypatch,
):
    """
    Verify that unsupported account roles are rejected
    before individual delivery records are retrieved.
    """

    def unexpected_lookup(delivery_id):
        pytest.fail(
            "Delivery lookup occurred before authorization"
        )

    monkeypatch.setattr(
        delivery_service,
        "get_delivery",
        unexpected_lookup,
    )

    user = {
        "id": "driver-1",
        "role": "driver",
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.get_delivery_details(
            delivery_id="delivery-1",
            user=user,
        )


# ============================================================
# Order Delivery Retrieval
# ============================================================

def test_get_order_deliveries(
    retrieval_storage,
    delivery_data,
    admin_user,
):
    """
    Verify that order-specific retrieval returns all
    deliveries associated with the requested order.
    """

    result = delivery_service.get_order_deliveries(
        order_id="order-1",
        user=admin_user,
    )

    assert len(result) == 2

    assert {
        delivery["id"]
        for delivery in result
    } == {
        delivery_data[0]["id"],
        delivery_data[1]["id"],
    }


def test_get_order_deliveries_includes_historical_records(
    retrieval_storage,
    admin_user,
):
    """
    Verify that both active and historical deliveries
    are returned for an accessible order.
    """

    result = delivery_service.get_order_deliveries(
        order_id="order-1",
        user=admin_user,
    )

    assert {
        delivery["status"]
        for delivery in result
    } == {
        "cancelled",
        "assigned",
    }


def test_get_order_deliveries_excludes_unrelated_records(
    retrieval_storage,
    admin_user,
):
    """
    Verify that deliveries associated with other orders
    are excluded from the returned collection.
    """

    result = delivery_service.get_order_deliveries(
        order_id="order-1",
        user=admin_user,
    )

    assert len(result) == 2

    assert all(
        delivery["order_id"] == "order-1"
        for delivery in result
    )


def test_get_order_deliveries_empty_collection(
    delivery_service_storage,
    admin_user,
):
    """
    Verify that an existing order without deliveries
    produces an empty delivery collection.
    """

    result = delivery_service.get_order_deliveries(
        order_id="order-1",
        user=admin_user,
    )

    assert result == []


def test_get_order_deliveries_order_not_found(
    retrieval_storage,
    admin_user,
):
    """
    Verify that a nonexistent order raises a resource
    not found exception rather than returning an
    empty delivery collection.
    """

    with pytest.raises(
        ResourceNotFoundError,
        match="Order not found",
    ):
        delivery_service.get_order_deliveries(
            order_id="missing-order",
            user=admin_user,
        )


def test_get_order_deliveries_sorted_newest_first(
    retrieval_storage,
    delivery_data,
    admin_user,
):
    """
    Verify that deliveries are sorted chronologically
    from newest to oldest regardless of storage order.
    """

    older = {
        **delivery_data[0],
        "created_at": "2026-01-01T10:00:00Z",
        "updated_at": "2026-01-01T10:30:00Z",
    }

    newer = {
        **delivery_data[1],
        "created_at": "2026-01-02T10:00:00Z",
        "updated_at": "2026-01-02T10:30:00Z",
    }

    save_deliveries([
        older,
        newer,
    ])

    result = delivery_service.get_order_deliveries(
        order_id="order-1",
        user=admin_user,
    )

    assert [
        delivery["id"]
        for delivery in result
    ] == [
        newer["id"],
        older["id"],
    ]


def test_get_order_deliveries_handles_timezone_offsets(
    retrieval_storage,
    delivery_data,
    admin_user,
):
    """
    Verify that delivery ordering is based on actual
    chronological timestamps rather than string ordering.

    The first record has an earlier local clock time
    but a later corresponding UTC timestamp.
    """

    newer = {
        **delivery_data[0],
        "created_at": "2026-01-01T09:00:00-08:00",
        "updated_at": "2026-01-01T09:30:00-08:00",
    }

    older = {
        **delivery_data[1],
        "created_at": "2026-01-01T12:00:00Z",
        "updated_at": "2026-01-01T12:30:00Z",
    }

    save_deliveries([
        older,
        newer,
    ])

    result = delivery_service.get_order_deliveries(
        order_id="order-1",
        user=admin_user,
    )

    assert [
        delivery["id"]
        for delivery in result
    ] == [
        newer["id"],
        older["id"],
    ]


def test_get_order_deliveries_preserves_storage(
    retrieval_storage,
    admin_user,
):
    """
    Verify that retrieving and sorting deliveries does
    not modify persistent delivery records.
    """

    before = load_deliveries()

    delivery_service.get_order_deliveries(
        order_id="order-1",
        user=admin_user,
    )

    assert load_deliveries() == before


# ============================================================
# Order Delivery Retrieval Authorization
# ============================================================

def test_customer_can_retrieve_own_order_deliveries(
    retrieval_storage,
):
    """
    Verify that customers may retrieve all deliveries
    associated with their own orders.
    """

    user = {
        "id": "customer-1",
        "role": "customer",
        "active": True,
    }

    result = delivery_service.get_order_deliveries(
        order_id="order-1",
        user=user,
    )

    assert len(result) == 2


def test_customer_cannot_retrieve_other_order_deliveries(
    retrieval_storage,
):
    """
    Verify that customers cannot retrieve another
    customer's delivery collection.
    """

    user = {
        "id": "customer-2",
        "role": "customer",
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.get_order_deliveries(
            order_id="order-1",
            user=user,
        )


def test_owner_can_retrieve_restaurant_order_deliveries(
    retrieval_storage,
    owner_user,
):
    """
    Verify that restaurant owners may retrieve deliveries
    for orders associated with restaurants they own.
    """

    result = delivery_service.get_order_deliveries(
        order_id="order-1",
        user=owner_user,
    )

    assert len(result) == 2


def test_owner_cannot_retrieve_other_order_deliveries(
    retrieval_storage,
    owner_user,
):
    """
    Verify that restaurant owners cannot retrieve
    deliveries associated with unrelated restaurants.
    """

    with pytest.raises(PermissionDeniedError):
        delivery_service.get_order_deliveries(
            order_id="order-2",
            user=owner_user,
        )


@pytest.mark.parametrize(
    "role",
    [
        "driver",
        "unknown",
    ],
)
def test_unauthorized_role_cannot_retrieve_order_deliveries(
    retrieval_storage,
    role,
):
    """
    Verify that unsupported account roles cannot
    retrieve order delivery collections.
    """

    user = {
        "id": "unauthorized-1",
        "role": role,
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.get_order_deliveries(
            order_id="order-1",
            user=user,
        )


def test_order_delivery_retrieval_authorizes_before_lookup(
    monkeypatch,
):
    """
    Verify that unsupported roles are rejected before
    associated orders are retrieved.
    """

    def unexpected_lookup(order_id):
        pytest.fail(
            "Order lookup occurred before authorization"
        )

    monkeypatch.setattr(
        delivery_service,
        "get_delivery_order",
        unexpected_lookup,
    )

    user = {
        "id": "driver-1",
        "role": "driver",
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.get_order_deliveries(
            order_id="order-1",
            user=user,
        )


def test_order_delivery_ownership_verified_before_lookup(
    retrieval_storage,
    monkeypatch,
):
    """
    Verify that resource ownership is checked before
    the associated delivery collection is retrieved.
    """

    def unexpected_lookup(order_id):
        pytest.fail(
            "Deliveries retrieved before ownership validation"
        )

    monkeypatch.setattr(
        delivery_service,
        "load_deliveries_by_order",
        unexpected_lookup,
    )

    user = {
        "id": "customer-2",
        "role": "customer",
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):
        delivery_service.get_order_deliveries(
            order_id="order-1",
            user=user,
        )


# ============================================================
# Delivery Status Transition Validation
# ============================================================

@pytest.mark.parametrize(
    "current_status,new_status",
    [
        ("pending", "cancelled"),
        ("assigned", "cancelled"),
        ("assigned", "out_for_delivery"),
        ("out_for_delivery", "delivered"),
    ],
)
def test_validate_supported_delivery_status_transition(
    current_status,
    new_status,
):
    """
    Verify that supported delivery status transitions
    pass lifecycle validation.
    """

    delivery = {
        "status": current_status,
    }

    delivery_service.validate_delivery_status_transition(
        delivery,
        new_status,
    )


@pytest.mark.parametrize(
    "current_status,new_status",
    [
        # Driver assignment must use its own operation.
        ("pending", "assigned"),

        # Pending deliveries cannot skip assignment.
        ("pending", "pending"),
        ("pending", "out_for_delivery"),
        ("pending", "delivered"),

        # Assigned deliveries cannot move backwards
        # or skip dispatch.
        ("assigned", "pending"),
        ("assigned", "assigned"),
        ("assigned", "delivered"),

        # Dispatched deliveries cannot be reassigned,
        # cancelled, or dispatched again.
        ("out_for_delivery", "pending"),
        ("out_for_delivery", "assigned"),
        ("out_for_delivery", "out_for_delivery"),
        ("out_for_delivery", "cancelled"),

        # Delivered records are terminal.
        ("delivered", "pending"),
        ("delivered", "assigned"),
        ("delivered", "out_for_delivery"),
        ("delivered", "delivered"),
        ("delivered", "cancelled"),

        # Cancelled records are terminal.
        ("cancelled", "pending"),
        ("cancelled", "assigned"),
        ("cancelled", "out_for_delivery"),
        ("cancelled", "delivered"),
        ("cancelled", "cancelled"),

        # Unsupported status values.
        ("assigned", "unknown"),
        ("assigned", ""),
        ("assigned", "OUT_FOR_DELIVERY"),
    ],
)
def test_reject_unsupported_delivery_status_transition(
    current_status,
    new_status,
):
    """
    Verify that invalid lifecycle transitions raise
    an invalid operation exception.
    """

    delivery = {
        "status": current_status,
    }

    with pytest.raises(InvalidOperationError):

        delivery_service.validate_delivery_status_transition(
            delivery,
            new_status,
        )


# ============================================================
# Successful Delivery Dispatch
# ============================================================

def test_dispatch_delivery(
    assigned_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that an assigned delivery can be dispatched
    when its associated order is ready.
    """

    result = delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    assert result["status"] == "out_for_delivery"

    assert result["driver_id"] == (
        assigned_delivery["driver_id"]
    )

    assert result["delivered_at"] is None

    assert load_delivery_by_id(
        assigned_delivery["id"]
    ) == result


def test_dispatch_synchronizes_order_status(
    dispatched_delivery,
    delivery_service_storage,
):
    """
    Verify that dispatching a delivery also marks
    its associated order as out for delivery.
    """

    order = load_order_by_id(
        dispatched_delivery["order_id"],
        path=delivery_service_storage,
    )

    assert dispatched_delivery["status"] == (
        "out_for_delivery"
    )

    assert order["status"] == "out_for_delivery"


def test_dispatch_preserves_delivery_information(
    assigned_delivery,
    admin_user,
):
    """
    Verify that dispatch does not alter delivery
    identifiers, associations, or creation timestamps.
    """

    result = delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    for field in (
        "id",
        "order_id",
        "driver_id",
        "created_at",
    ):
        assert result[field] == assigned_delivery[field]


def test_dispatch_updates_modification_timestamp(
    assigned_delivery,
    admin_user,
):
    """
    Verify that dispatch records an updated UTC
    modification timestamp.
    """

    before = datetime.now(timezone.utc)

    result = delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    after = datetime.now(timezone.utc)

    updated_at = datetime.fromisoformat(
        result["updated_at"].replace("Z", "+00:00")
    )

    assert updated_at.utcoffset() == timedelta(0)
    assert before <= updated_at <= after


def test_dispatch_preserves_unrelated_orders(
    assigned_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that dispatch modifies only the associated
    order and its lifecycle status.
    """

    before = load_orders(
        path=delivery_service_storage,
    )

    delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    expected = [
        {
            **order,
            "status": "out_for_delivery",
        }
        if order["id"] == assigned_delivery["order_id"]
        else order
        for order in before
    ]

    assert load_orders(
        path=delivery_service_storage,
    ) == expected


# ============================================================
# Delivery Dispatch Requirements
# ============================================================

@pytest.mark.parametrize(
    "order_status",
    [
        "placed",
        "confirmed",
        "preparing",
        "out_for_delivery",
        "delivered",
        "cancelled",
        "unknown",
    ],
)
def test_dispatch_requires_ready_order(
    assigned_delivery,
    set_order_status,
    delivery_service_storage,
    admin_user,
    order_status,
):
    """
    Verify that only ready orders may be dispatched.

    Unsuccessful dispatch must preserve both
    delivery and order storage.
    """

    set_order_status(
        assigned_delivery["order_id"],
        order_status,
    )

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(
        InvalidOperationError,
        match="Order must be ready",
    ):

        delivery_service.update_delivery_status(
            delivery_id=assigned_delivery["id"],
            new_status="out_for_delivery",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_pending_delivery_cannot_be_dispatched(
    pending_delivery,
    admin_user,
):
    """
    Verify that pending deliveries cannot bypass
    the driver assignment stage.
    """

    before = load_deliveries()

    with pytest.raises(InvalidOperationError):

        delivery_service.update_delivery_status(
            delivery_id=pending_delivery["id"],
            new_status="out_for_delivery",
            user=admin_user,
        )

    assert load_deliveries() == before


def test_dispatch_requires_assigned_driver(
    assigned_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that even an assigned delivery record
    cannot be dispatched without a driver identifier.

    This test represents inconsistent stored data.
    """

    deliveries = load_deliveries()

    for delivery in deliveries:

        if delivery["id"] == assigned_delivery["id"]:
            delivery["driver_id"] = None

    save_deliveries(deliveries)

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(
        InvalidOperationError,
        match="Delivery must have an assigned driver",
    ):

        delivery_service.update_delivery_status(
            delivery_id=assigned_delivery["id"],
            new_status="out_for_delivery",
            user=admin_user,
        )

    assert load_deliveries() == deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


@pytest.mark.parametrize(
    "account",
    [
        None,
        {
            "role": "driver",
            "active": False,
        },
        {
            "role": "customer",
            "active": True,
        },
    ],
    ids=[
        "missing-driver",
        "inactive-driver",
        "changed-role",
    ],
)
def test_dispatch_revalidates_driver_eligibility(
    assigned_delivery,
    delivery_service_storage,
    admin_user,
    monkeypatch,
    account,
):
    """
    Verify that dispatch revalidates driver eligibility
    rather than relying on the original assignment.

    Accounts may have been deleted, deactivated,
    or assigned a different role after assignment.
    """

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    monkeypatch.setattr(
        delivery_service,
        "load_customer_by_id",
        lambda driver_id: account,
    )

    expected_error = (
        ResourceNotFoundError
        if account is None
        else InvalidOperationError
    )

    with pytest.raises(expected_error):

        delivery_service.update_delivery_status(
            delivery_id=assigned_delivery["id"],
            new_status="out_for_delivery",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


# ============================================================
# Driver Dispatch Availability
# ============================================================

@pytest.fixture
def second_assigned_delivery(
    assigned_delivery,
    set_order_status,
    admin_user,
):
    """
    Provide a second delivery assigned to the same
    driver as the first assigned delivery.
    """

    set_order_status(
        "order-2",
        "ready",
    )

    second = delivery_service.create_delivery(
        order_id="order-2",
        user=admin_user,
    )

    return delivery_service.assign_driver(
        delivery_id=second["id"],
        driver_id=assigned_delivery["driver_id"],
        user=admin_user,
    )


def test_driver_cannot_dispatch_two_deliveries(
    assigned_delivery,
    second_assigned_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that a driver cannot simultaneously have
    two deliveries out for delivery.
    """

    delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(
        ResourceConflictError,
        match="Driver already has a delivery",
    ):

        delivery_service.update_delivery_status(
            delivery_id=second_assigned_delivery["id"],
            new_status="out_for_delivery",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_driver_available_after_delivery_completion(
    assigned_delivery,
    second_assigned_delivery,
    admin_user,
):
    """
    Verify that completing a dispatched delivery
    makes its driver available for another delivery.
    """

    delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="delivered",
        user=admin_user,
    )

    result = delivery_service.update_delivery_status(
        delivery_id=second_assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    assert result["status"] == "out_for_delivery"


def test_different_drivers_can_dispatch_simultaneously(
    assigned_delivery,
    second_assigned_delivery,
    driver_accounts,
    admin_user,
):
    """
    Verify that the dispatch restriction applies to
    individual drivers rather than all deliveries.
    """

    delivery_service.assign_driver(
        delivery_id=second_assigned_delivery["id"],
        driver_id=driver_accounts["alternative"]["id"],
        user=admin_user,
    )

    first = delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    second = delivery_service.update_delivery_status(
        delivery_id=second_assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    assert first["status"] == "out_for_delivery"
    assert second["status"] == "out_for_delivery"

    assert first["driver_id"] != second["driver_id"]


def test_concurrent_dispatch_prevents_driver_conflict(
    assigned_delivery,
    second_assigned_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that simultaneous dispatch requests for
    the same driver cannot bypass availability checks.

    Exactly one dispatch should succeed.
    """

    barrier = Barrier(2)

    def attempt_dispatch(delivery_id):

        barrier.wait(timeout=5)

        try:

            delivery_service.update_delivery_status(
                delivery_id=delivery_id,
                new_status="out_for_delivery",
                user=admin_user,
            )

            return "success"

        except ResourceConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as executor:

        first = executor.submit(
            attempt_dispatch,
            assigned_delivery["id"],
        )

        second = executor.submit(
            attempt_dispatch,
            second_assigned_delivery["id"],
        )

        outcomes = [
            first.result(timeout=10),
            second.result(timeout=10),
        ]

    assert sorted(outcomes) == [
        "conflict",
        "success",
    ]

    deliveries = [
        load_delivery_by_id(
            assigned_delivery["id"]
        ),
        load_delivery_by_id(
            second_assigned_delivery["id"]
        ),
    ]

    assert {
        delivery["status"]
        for delivery in deliveries
    } == {
        "assigned",
        "out_for_delivery",
    }

    # Verify that the successful dispatch synchronized
    # its order while the rejected dispatch did not.
    for delivery in deliveries:

        order = load_order_by_id(
            delivery["order_id"],
            path=delivery_service_storage,
        )

        expected_status = (
            "out_for_delivery"
            if delivery["status"] == "out_for_delivery"
            else "ready"
        )

        assert order["status"] == expected_status


# ============================================================
# Delivery Completion
# ============================================================

def test_complete_delivery(
    dispatched_delivery,
    admin_user,
):
    """
    Verify that a dispatched delivery can be
    successfully completed.
    """

    result = delivery_service.update_delivery_status(
        delivery_id=dispatched_delivery["id"],
        new_status="delivered",
        user=admin_user,
    )

    assert result["status"] == "delivered"

    assert load_delivery_by_id(
        result["id"]
    ) == result


def test_completion_synchronizes_order_status(
    completed_delivery,
    delivery_service_storage,
):
    """
    Verify that delivery completion marks the
    associated order as delivered.
    """

    order = load_order_by_id(
        completed_delivery["order_id"],
        path=delivery_service_storage,
    )

    assert completed_delivery["status"] == "delivered"
    assert order["status"] == "delivered"


def test_completion_records_utc_timestamp(
    dispatched_delivery,
    admin_user,
):
    """
    Verify that completion records a UTC timestamp
    corresponding to the completion operation.
    """

    before = datetime.now(timezone.utc)

    result = delivery_service.update_delivery_status(
        delivery_id=dispatched_delivery["id"],
        new_status="delivered",
        user=admin_user,
    )

    after = datetime.now(timezone.utc)

    delivered_at = datetime.fromisoformat(
        result["delivered_at"].replace("Z", "+00:00")
    )

    assert delivered_at.utcoffset() == timedelta(0)
    assert before <= delivered_at <= after

    # Completion and modification must use the
    # same timestamp.
    assert result["delivered_at"] == result["updated_at"]


def test_completion_preserves_delivery_information(
    dispatched_delivery,
    admin_user,
):
    """
    Verify that completion preserves the original
    delivery identifiers and associations.
    """

    result = delivery_service.update_delivery_status(
        delivery_id=dispatched_delivery["id"],
        new_status="delivered",
        user=admin_user,
    )

    for field in (
        "id",
        "order_id",
        "driver_id",
        "created_at",
    ):
        assert result[field] == dispatched_delivery[field]


@pytest.mark.parametrize(
    "order_status",
    [
        "placed",
        "confirmed",
        "preparing",
        "ready",
        "delivered",
        "cancelled",
        "unknown",
    ],
)
def test_completion_requires_dispatched_order(
    dispatched_delivery,
    set_order_status,
    delivery_service_storage,
    admin_user,
    order_status,
):
    """
    Verify that completing a delivery requires its
    associated order to be out for delivery.
    """

    set_order_status(
        dispatched_delivery["order_id"],
        order_status,
    )

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(
        InvalidOperationError,
        match="Order must be out for delivery",
    ):

        delivery_service.update_delivery_status(
            delivery_id=dispatched_delivery["id"],
            new_status="delivered",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_completion_requires_driver_association(
    dispatched_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that an inconsistent dispatched delivery
    without a driver cannot be completed.
    """

    deliveries = load_deliveries()

    for delivery in deliveries:

        if delivery["id"] == dispatched_delivery["id"]:
            delivery["driver_id"] = None

    save_deliveries(deliveries)

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(
        InvalidOperationError,
        match="Delivery must have an assigned driver",
    ):

        delivery_service.update_delivery_status(
            delivery_id=dispatched_delivery["id"],
            new_status="delivered",
            user=admin_user,
        )

    assert load_deliveries() == deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_completion_allowed_after_driver_deactivation(
    dispatched_delivery,
    admin_user,
    monkeypatch,
):
    """
    Verify that driver deactivation after dispatch
    does not prevent authorized delivery completion.
    """

    monkeypatch.setattr(
        delivery_service,
        "load_customer_by_id",
        lambda driver_id: {
            "id": driver_id,
            "role": "driver",
            "active": False,
        },
    )

    result = delivery_service.update_delivery_status(
        delivery_id=dispatched_delivery["id"],
        new_status="delivered",
        user=admin_user,
    )

    assert result["status"] == "delivered"


def test_completed_delivery_cannot_be_completed_again(
    completed_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that repeated completion is rejected
    without overwriting the original completion timestamp.
    """

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(InvalidOperationError):

        delivery_service.update_delivery_status(
            delivery_id=completed_delivery["id"],
            new_status="delivered",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


# ============================================================
# Delivery Cancellation
# ============================================================

@pytest.mark.parametrize(
    "fixture_name",
    [
        "pending_delivery",
        "assigned_delivery",
    ],
)
def test_cancel_delivery_before_dispatch(
    request,
    fixture_name,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that pending and assigned deliveries
    may be cancelled without changing their orders.
    """

    delivery = request.getfixturevalue(
        fixture_name
    )

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    result = delivery_service.update_delivery_status(
        delivery_id=delivery["id"],
        new_status="cancelled",
        user=admin_user,
    )

    assert result["status"] == "cancelled"
    assert result["delivered_at"] is None
    assert result["driver_id"] == delivery["driver_id"]

    assert load_delivery_by_id(
        delivery["id"]
    ) == result

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_cancelled_delivery_allows_replacement(
    cancelled_delivery,
    admin_user,
):
    """
    Verify that cancelling a delivery releases its
    order for subsequent delivery creation.

    The cancelled record remains stored as part
    of the order's delivery history.
    """

    replacement = delivery_service.create_delivery(
        order_id=cancelled_delivery["order_id"],
        user=admin_user,
    )

    assert replacement["id"] != cancelled_delivery["id"]
    assert replacement["status"] == "pending"

    assert replacement["order_id"] == (
        cancelled_delivery["order_id"]
    )

    assert load_delivery_by_id(
        cancelled_delivery["id"]
    )["status"] == "cancelled"


@pytest.mark.parametrize(
    "fixture_name",
    [
        "dispatched_delivery",
        "completed_delivery",
        "cancelled_delivery",
    ],
)
def test_cancellation_rejects_ineligible_delivery(
    request,
    fixture_name,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that dispatched and terminal deliveries
    cannot be cancelled through status progression.
    """

    delivery = request.getfixturevalue(
        fixture_name
    )

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(InvalidOperationError):

        delivery_service.update_delivery_status(
            delivery_id=delivery["id"],
            new_status="cancelled",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


# ============================================================
# Delivery Status Update Authorization
# ============================================================

@pytest.mark.parametrize(
    "role",
    [
        "customer",
        "driver",
        "unknown",
    ],
)
def test_unauthorized_role_cannot_update_delivery_status(
    assigned_delivery,
    delivery_service_storage,
    role,
):
    """
    Verify that unauthorized account roles cannot
    modify delivery or associated order statuses.
    """

    user = {
        "id": "unauthorized-1",
        "role": role,
        "active": True,
    }

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(PermissionDeniedError):

        delivery_service.update_delivery_status(
            delivery_id=assigned_delivery["id"],
            new_status="out_for_delivery",
            user=user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


@pytest.mark.parametrize(
    "role",
    [
        "admin",
        "restaurant_owner",
    ],
)
def test_inactive_staff_cannot_update_delivery_status(
    assigned_delivery,
    role,
):
    """
    Verify that inactive staff cannot modify
    delivery statuses.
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

        delivery_service.update_delivery_status(
            delivery_id=assigned_delivery["id"],
            new_status="out_for_delivery",
            user=user,
        )


def test_owner_can_dispatch_own_restaurant_delivery(
    assigned_delivery,
    owner_user,
):
    """
    Verify that restaurant owners can dispatch
    deliveries belonging to restaurants they own.
    """

    result = delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=owner_user,
    )

    assert result["status"] == "out_for_delivery"


def test_owner_cannot_update_other_restaurant_delivery(
    second_assigned_delivery,
    delivery_service_storage,
    owner_user,
):
    """
    Verify that restaurant owners cannot update
    deliveries belonging to unrelated restaurants.
    """

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(PermissionDeniedError):

        delivery_service.update_delivery_status(
            delivery_id=second_assigned_delivery["id"],
            new_status="out_for_delivery",
            user=owner_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_status_update_authorizes_before_lookup(
    monkeypatch,
):
    """
    Verify that unauthorized roles are rejected
    before delivery records are retrieved.
    """

    def unexpected_lookup(delivery_id):

        pytest.fail(
            "Delivery retrieved before authorization"
        )

    monkeypatch.setattr(
        delivery_service,
        "get_delivery",
        unexpected_lookup,
    )

    user = {
        "id": "customer-1",
        "role": "customer",
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):

        delivery_service.update_delivery_status(
            delivery_id="delivery-1",
            new_status="cancelled",
            user=user,
        )


# ============================================================
# Status Update Resource Validation
# ============================================================

def test_update_delivery_status_delivery_not_found(
    delivery_service_storage,
    admin_user,
):
    """
    Verify that updating a nonexistent delivery
    raises a resource not found exception.
    """

    with pytest.raises(
        ResourceNotFoundError,
        match="Delivery not found",
    ):

        delivery_service.update_delivery_status(
            delivery_id="missing-delivery",
            new_status="cancelled",
            user=admin_user,
        )


def test_status_update_requires_existing_order(
    assigned_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that an orphaned delivery cannot
    progress without its associated order.
    """

    orders = load_orders(
        path=delivery_service_storage,
    )

    remaining = [
        order
        for order in orders
        if order["id"] != assigned_delivery["order_id"]
    ]

    save_orders(
        remaining,
        path=delivery_service_storage,
    )

    before_deliveries = load_deliveries()

    with pytest.raises(
        ResourceNotFoundError,
        match="Order not found",
    ):

        delivery_service.update_delivery_status(
            delivery_id=assigned_delivery["id"],
            new_status="out_for_delivery",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries


# ============================================================
# Delivery Status Persistence Recovery
# ============================================================

@pytest.mark.parametrize(
    "fixture_name,new_status",
    [
        ("assigned_delivery", "out_for_delivery"),
        ("dispatched_delivery", "delivered"),
    ],
)
def test_status_update_recovers_from_persistence_failure(
    request,
    fixture_name,
    new_status,
    delivery_service_storage,
    admin_user,
    monkeypatch,
):
    """
    Verify that unsuccessful delivery persistence
    restores the associated order during dispatch
    and completion operations.
    """

    delivery = request.getfixturevalue(
        fixture_name
    )

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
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
        "update_delivery",
        failed_delivery_update,
    )

    with pytest.raises(
        OSError,
        match="Simulated delivery persistence failure",
    ):

        delivery_service.update_delivery_status(
            delivery_id=delivery["id"],
            new_status=new_status,
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders
