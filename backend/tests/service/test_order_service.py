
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

from app.services.order_service import (
    get_order,
    get_order_status,
    get_orders_by_customer,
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
