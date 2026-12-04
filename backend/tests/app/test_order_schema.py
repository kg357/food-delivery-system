
"""
Automated tests for the Order schema's status validation.

These tests confirm that:
    - Orders default to the "placed" status.
    - Every supported status is accepted.
    - Unsupported statuses are rejected.
"""


import pytest
from pydantic import ValidationError

from app.core.order_status import ORDER_STATUSES
from app.schemas.order import Order


def make_order(**overrides):
    """
    Build the data for a valid order, with optional overrides.
    """

    data = {
        "id": "order-1",
        "customer_id": "customer-1",
        "restaurant_id": 1,
        "items": [
            {
                "item_id": "item-1",
                "name": "Burger",
                "description": "A burger",
                "quantity": 1,
                "unit_price": 10.0,
                "total_price": 10.0,
            }
        ],
        "subtotal": 10.0,
        "total": 10.0,
    }
    data.update(overrides)

    return data


def test_order_defaults_to_placed_status():
    order = Order(**make_order())

    assert order.status == "placed"


@pytest.mark.parametrize("status", ORDER_STATUSES)
def test_order_accepts_every_supported_status(status):
    order = Order(**make_order(status=status))

    assert order.status == status


@pytest.mark.parametrize(
    "bad_status",
    ["banana", "Placed", "canceled", " placed", ""],
)
def test_order_rejects_unsupported_status(bad_status):
    with pytest.raises(ValidationError):
        Order(**make_order(status=bad_status))
