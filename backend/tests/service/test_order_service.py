
"""
Tests for the order service layer.

These tests verify:
    - Retrieval of individual orders.
    - Rejection of nonexistent order identifiers.
    - Retrieval of customer-specific order histories.
    - Exclusion of orders belonging to other customers.
    - Handling customers without recorded orders.
    - Handling empty order storage.
    - Preservation of persistent order records during retrieval.
    - Cancelling orders, and which orders can be cancelled.
    - Cancelled orders staying in the customer's history.

The actual order service and repository implementations
are used with isolated temporary JSON storage.

Repository references within the service are redirected
to temporary storage because their default storage paths
are established when the functions are defined.

Service functions are invoked directly without submitting
HTTP requests through FastAPI.

Order ownership authorization is tested separately in
the order API route tests.
"""


import pytest

import json

from app.services.order_service import (
    InvalidStatusTransitionError,
    OrderNotCancellableError,
    cancel_order,
    customer_owns_order,
    get_order,
    get_order_status,
    get_orders_by_customer,
    staff_can_manage_order,
    update_order_status,
)


# ============================================================
# Test Constants
# ============================================================

CUSTOMER_ID = "customer-1"
OTHER_CUSTOMER_ID = "customer-2"
CUSTOMER_WITHOUT_ORDERS = "customer-3"

ORDER_ID = "order-1"
MISSING_ORDER_ID = "missing-order"


# ============================================================
# Individual Order Retrieval
# ============================================================

def test_get_order_returns_matching_order(
    populated_order_storage,
    order_data,
):
    """
    Verify that the service retrieves the requested order.

    The complete stored order record should be returned,
    including purchased items, monetary totals, order
    status, and historical account snapshots.
    """

    result = get_order(ORDER_ID)

    assert result == order_data[0]


@pytest.mark.parametrize(
    ("order_id", "record_index"),
    [
        ("order-2", 1),
        ("order-3", 2),
    ],
)
def test_get_order_returns_correct_record(
    populated_order_storage,
    order_data,
    order_id,
    record_index,
):
    """
    Verify that order retrieval respects the supplied ID.

    Retrieving an order must not simply return the first
    record in persistent storage.
    """

    result = get_order(order_id)

    assert result == order_data[record_index]


# ============================================================
# Missing Order Handling
# ============================================================

def test_get_order_raises_error_for_missing_order(
    populated_order_storage,
):
    """
    Verify that requesting a nonexistent order raises ValueError.

    The repository returns None when no matching order exists.

    The order service is responsible for converting that
    result into a descriptive business-level exception.
    """

    with pytest.raises(
        ValueError,
        match="Order not found",
    ):
        get_order(MISSING_ORDER_ID)


def test_get_order_from_empty_storage_raises_error(
    isolated_order_storage,
):
    """
    Verify that individual retrieval handles empty storage.

    Requesting an order from an empty collection must
    produce the same missing-order exception as requesting
    an unknown identifier from a populated collection.
    """

    with pytest.raises(
        ValueError,
        match="Order not found",
    ):
        get_order(ORDER_ID)


# ============================================================
# Customer Order History Retrieval
# ============================================================

@pytest.mark.parametrize(
    ("customer_id", "record_indices"),
    [
        (
            CUSTOMER_ID,
            [0, 2],
        ),
        (
            OTHER_CUSTOMER_ID,
            [1],
        ),
    ],
    ids=[
        "multiple-orders",
        "single-order",
    ],
)
def test_get_orders_by_customer_returns_matching_orders(
    populated_order_storage,
    order_data,
    customer_id,
    record_indices,
):
    """
    Verify that customer order histories contain only
    the requested customer's orders.

    The sample data contains multiple customers and
    restaurants.

    Customer-specific retrieval must include every
    associated order while excluding unrelated records.
    """

    result = get_orders_by_customer(
        customer_id
    )

    expected = [
        order_data[index]
        for index in record_indices
    ]

    assert isinstance(result, list)
    assert result == expected

    assert all(
        order["customer_id"] == customer_id
        for order in result
    )


# ============================================================
# Empty Order History Handling
# ============================================================

def test_get_orders_by_customer_returns_empty_list(
    populated_order_storage,
):
    """
    Verify that customers without orders receive an empty list.

    Other customers have existing orders in storage, but
    none belong to the requested customer.

    An empty order history is a valid result and should
    not raise a missing-resource exception.
    """

    result = get_orders_by_customer(
        CUSTOMER_WITHOUT_ORDERS
    )

    assert result == []


def test_get_customer_orders_from_empty_storage(
    isolated_order_storage,
):
    """
    Verify that order history retrieval supports empty storage.

    When no orders have been recorded, the service should
    return an empty collection for the requested customer.
    """

    result = get_orders_by_customer(
        CUSTOMER_ID
    )

    assert result == []


# ============================================================
# Order Retrieval and Data Preservation
# ============================================================

def test_order_retrieval_does_not_modify_storage(
    populated_order_storage,
):
    """
    Verify that order retrieval does not modify saved records.

    Individual retrieval and customer history retrieval
    are read-only operations.

    The contents of the persistent storage file should
    remain unchanged after both operations.
    """

    original = populated_order_storage.read_bytes()

    get_order(ORDER_ID)

    get_orders_by_customer(CUSTOMER_ID)

    assert (
        populated_order_storage.read_bytes()
        == original
    )


# ============================================================
# Orders Saved Without a Status
# ============================================================

def make_old_order(order_id="old-order", customer_id=CUSTOMER_ID):
    """
    Build an order saved before statuses existed.

    The record intentionally has no status field.
    """

    return {
        "id": order_id,
        "customer_id": customer_id,
        "restaurant_id": 1,
        "items": [],
        "subtotal": 0.0,
        "total": 0.0,
    }


def test_get_order_without_status_reads_as_placed(
    isolated_order_storage,
):
    """
    Verify that an older order with no status reads as placed.
    """

    import json

    isolated_order_storage.write_text(
        json.dumps([make_old_order()]),
        encoding="utf-8",
    )

    order = get_order("old-order")

    assert order["status"] == "placed"


def test_customer_orders_without_status_read_as_placed(
    isolated_order_storage,
):
    """
    Verify that older orders in a history read as placed.
    """

    import json

    isolated_order_storage.write_text(
        json.dumps([make_old_order()]),
        encoding="utf-8",
    )

    orders = get_orders_by_customer(CUSTOMER_ID)

    assert [order["status"] for order in orders] == ["placed"]


def test_reading_order_without_status_does_not_modify_storage(
    isolated_order_storage,
):
    """
    Verify that defaulting the status does not rewrite the file.

    The default is applied to a copy, so the stored record
    stays exactly as it was saved.
    """

    import json

    isolated_order_storage.write_text(
        json.dumps([make_old_order()]),
        encoding="utf-8",
    )
    before = isolated_order_storage.read_text(encoding="utf-8")

    get_order("old-order")
    get_orders_by_customer(CUSTOMER_ID)

    after = isolated_order_storage.read_text(encoding="utf-8")

    assert after == before


def test_existing_status_is_not_replaced(
    populated_order_storage,
    order_data,
):
    """
    Verify that an order which already has a status keeps it.
    """

    order = get_order(ORDER_ID)

    assert order["status"] == order_data[0]["status"]


# ============================================================
# Order Status Retrieval
# ============================================================

def test_get_order_status_returns_id_owner_and_status(
    populated_order_storage,
):
    """
    Verify that the service returns the order's id, owner,
    and current status.
    """

    result = get_order_status(ORDER_ID)

    assert result == {
        "id": ORDER_ID,
        "customer_id": CUSTOMER_ID,
        "status": "placed",
    }


def test_get_order_status_raises_error_for_missing_order(
    populated_order_storage,
):
    """
    Verify that an unknown order identifier raises ValueError.
    """

    with pytest.raises(ValueError, match="Order not found"):
        get_order_status(MISSING_ORDER_ID)


def test_get_order_status_defaults_to_placed(
    isolated_order_storage,
):
    """
    Verify that an older order with no status reports placed.
    """

    import json

    isolated_order_storage.write_text(
        json.dumps([make_old_order()]),
        encoding="utf-8",
    )

    assert get_order_status("old-order")["status"] == "placed"


# ============================================================
# Order Status Updates
# ============================================================

def stored_status(storage, order_id):
    """
    Read an order's status directly from the storage file.
    """

    orders = json.loads(storage.read_text(encoding="utf-8"))

    return next(o["status"] for o in orders if o["id"] == order_id)


def test_update_order_status_changes_and_saves_the_status(
    populated_order_storage,
):
    result = update_order_status(ORDER_ID, "confirmed")

    assert result == {"id": ORDER_ID, "status": "confirmed"}
    assert stored_status(populated_order_storage, ORDER_ID) == "confirmed"


def test_update_order_status_changes_nothing_but_the_status(
    populated_order_storage,
    order_data,
):
    update_order_status(ORDER_ID, "confirmed")

    stored = json.loads(
        populated_order_storage.read_text(encoding="utf-8")
    )

    assert stored[0] == {**order_data[0], "status": "confirmed"}
    assert stored[1:] == order_data[1:]


def test_order_can_move_through_every_step(populated_order_storage):
    for status in (
        "confirmed",
        "preparing",
        "ready",
        "out_for_delivery",
        "delivered",
    ):
        result = update_order_status(ORDER_ID, status)

        assert result["status"] == status

    assert stored_status(populated_order_storage, ORDER_ID) == "delivered"


@pytest.mark.parametrize(
    "new_status",
    ["preparing", "ready", "out_for_delivery", "delivered", "placed"],
)
def test_placed_order_cannot_skip_or_stay(
    populated_order_storage,
    new_status,
):
    with pytest.raises(InvalidStatusTransitionError):
        update_order_status(ORDER_ID, new_status)

    assert stored_status(populated_order_storage, ORDER_ID) == "placed"


def test_rejected_change_has_a_clear_message(populated_order_storage):
    with pytest.raises(
        InvalidStatusTransitionError,
        match="Cannot change an order from placed to delivered",
    ):
        update_order_status(ORDER_ID, "delivered")


@pytest.mark.parametrize("final_status", ["delivered", "cancelled"])
def test_final_orders_cannot_change(
    isolated_order_storage,
    final_status,
):
    order = {
        "id": "order-final",
        "customer_id": CUSTOMER_ID,
        "restaurant_id": 1,
        "items": [],
        "subtotal": 0.0,
        "total": 0.0,
        "status": final_status,
    }
    isolated_order_storage.write_text(
        json.dumps([order]),
        encoding="utf-8",
    )

    for new_status in ("confirmed", "placed", "cancelled", "delivered"):
        with pytest.raises(InvalidStatusTransitionError):
            update_order_status("order-final", new_status)

    assert stored_status(isolated_order_storage, "order-final") == final_status


def test_update_order_status_raises_error_for_missing_order(
    populated_order_storage,
):
    with pytest.raises(ValueError, match="Order not found"):
        update_order_status(MISSING_ORDER_ID, "confirmed")


def test_order_without_status_can_be_confirmed(
    isolated_order_storage,
):
    isolated_order_storage.write_text(
        json.dumps([make_old_order()]),
        encoding="utf-8",
    )

    result = update_order_status("old-order", "confirmed")

    assert result["status"] == "confirmed"


# ============================================================
# Staff Access to Orders
# ============================================================

def test_admin_can_manage_any_order(
    isolated_restaurant_storage,
    order_data,
):
    admin = {"id": "admin-1", "role": "admin", "active": True}

    assert all(staff_can_manage_order(o, admin) for o in order_data)


def test_owner_can_manage_orders_for_their_restaurant(
    isolated_restaurant_storage,
    order_data,
):
    owner = {"id": "owner1", "role": "restaurant_owner", "active": True}

    # Order 1 belongs to restaurant 1, which owner1 owns.
    assert staff_can_manage_order(order_data[0], owner) is True


def test_owner_cannot_manage_another_restaurants_orders(
    isolated_restaurant_storage,
    order_data,
):
    owner = {"id": "owner1", "role": "restaurant_owner", "active": True}

    # Order 2 belongs to restaurant 2, which owner2 owns.
    assert staff_can_manage_order(order_data[1], owner) is False


def test_customer_cannot_manage_orders(
    isolated_restaurant_storage,
    order_data,
):
    customer = {"id": "owner1", "role": "customer", "active": True}

    assert staff_can_manage_order(order_data[0], customer) is False


def test_owner_cannot_manage_order_of_missing_restaurant(
    isolated_restaurant_storage,
):
    owner = {"id": "owner1", "role": "restaurant_owner", "active": True}
    order = {"id": "x", "customer_id": "c", "restaurant_id": 999}

    assert staff_can_manage_order(order, owner) is False


# ============================================================
# Order Cancellation
# ============================================================

def make_order(status=None, order_id="order-x", customer_id=CUSTOMER_ID):
    """
    Build an order, leaving the status out when none is given.
    """

    order = {
        "id": order_id,
        "customer_id": customer_id,
        "restaurant_id": 1,
        "items": [],
        "subtotal": 0.0,
        "total": 0.0,
    }

    if status is not None:
        order["status"] = status

    return order


def test_cancel_order_changes_and_saves_the_status(populated_order_storage):
    result = cancel_order(ORDER_ID)

    assert result == {"id": ORDER_ID, "status": "cancelled"}
    assert stored_status(populated_order_storage, ORDER_ID) == "cancelled"


def test_cancel_order_changes_nothing_but_the_status(
    populated_order_storage,
    order_data,
):
    cancel_order(ORDER_ID)

    stored = json.loads(
        populated_order_storage.read_text(encoding="utf-8")
    )

    assert stored[0] == {**order_data[0], "status": "cancelled"}


@pytest.mark.parametrize("status", ["placed", "confirmed"])
def test_orders_that_have_not_started_preparing_can_be_cancelled(
    isolated_order_storage,
    status,
):
    isolated_order_storage.write_text(
        json.dumps([make_order(status)]),
        encoding="utf-8",
    )

    result = cancel_order("order-x")

    assert result["status"] == "cancelled"
    assert stored_status(isolated_order_storage, "order-x") == "cancelled"


def test_order_without_a_status_can_be_cancelled(isolated_order_storage):
    isolated_order_storage.write_text(
        json.dumps([make_order()]),
        encoding="utf-8",
    )

    assert cancel_order("order-x")["status"] == "cancelled"


@pytest.mark.parametrize(
    "status",
    ["preparing", "ready", "out_for_delivery", "delivered", "cancelled"],
)
def test_orders_that_have_started_preparing_cannot_be_cancelled(
    isolated_order_storage,
    status,
):
    isolated_order_storage.write_text(
        json.dumps([make_order(status)]),
        encoding="utf-8",
    )

    with pytest.raises(OrderNotCancellableError):
        cancel_order("order-x")

    assert stored_status(isolated_order_storage, "order-x") == status


def test_rejected_cancellation_has_a_clear_message(isolated_order_storage):
    isolated_order_storage.write_text(
        json.dumps([make_order("out_for_delivery")]),
        encoding="utf-8",
    )

    with pytest.raises(OrderNotCancellableError) as error:
        cancel_order("order-x")

    assert str(error.value) == (
        "Order cannot be cancelled because it is out for delivery"
    )


def test_not_cancellable_is_an_invalid_status_change():
    assert issubclass(OrderNotCancellableError, InvalidStatusTransitionError)


def test_cancelling_twice_is_rejected(populated_order_storage):
    cancel_order(ORDER_ID)

    with pytest.raises(OrderNotCancellableError):
        cancel_order(ORDER_ID)


def test_cancel_order_raises_error_for_missing_order(
    populated_order_storage,
):
    with pytest.raises(ValueError, match="Order not found"):
        cancel_order(MISSING_ORDER_ID)


def test_customer_owns_their_own_order():
    order = make_order(customer_id=CUSTOMER_ID)

    assert customer_owns_order(order, {"id": CUSTOMER_ID}) is True


def test_customer_does_not_own_another_customers_order():
    order = make_order(customer_id=CUSTOMER_ID)

    assert customer_owns_order(order, {"id": OTHER_CUSTOMER_ID}) is False


# ============================================================
# Cancelled Orders in History
# ============================================================

def test_cancelled_order_stays_in_the_customers_history(
    populated_order_storage,
):
    before = get_orders_by_customer(CUSTOMER_ID)

    cancel_order(ORDER_ID)

    after = get_orders_by_customer(CUSTOMER_ID)

    assert len(after) == len(before)
    assert ORDER_ID in [order["id"] for order in after]


def test_cancelled_order_keeps_every_other_detail(
    populated_order_storage,
    order_data,
):
    cancel_order(ORDER_ID)

    cancelled = next(
        order
        for order in get_orders_by_customer(CUSTOMER_ID)
        if order["id"] == ORDER_ID
    )

    assert cancelled == {**order_data[0], "status": "cancelled"}


def test_cancelling_one_order_leaves_the_others_alone(
    populated_order_storage,
    order_data,
):
    cancel_order(ORDER_ID)

    stored = json.loads(
        populated_order_storage.read_text(encoding="utf-8")
    )

    assert len(stored) == len(order_data)
    assert stored[1:] == order_data[1:]


def test_cancelled_order_can_still_be_retrieved(populated_order_storage):
    cancel_order(ORDER_ID)

    assert get_order(ORDER_ID)["status"] == "cancelled"
    assert get_order_status(ORDER_ID)["status"] == "cancelled"
