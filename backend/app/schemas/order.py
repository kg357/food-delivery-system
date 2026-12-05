
"""
Pydantic schemas for customer orders.

This module defines:
    - OrderItem: Represents an individual item in an order.
    - CustomerSnapshot: Preserves customer information.
    - RestaurantSnapshot: Preserves restaurant information.
    - Order: Represents a recorded customer order.
    - OrderStatusResponse: The id and status returned by the
      order status endpoint.
    - OrderStatusUpdate: A request to change an order's status.

Unlike shopping carts, orders contain recorded prices,
quantities, and totals rather than dynamically computed
monetary fields.

Customer and restaurant snapshots allow historical orders
to retain relevant information independently of subsequent
changes to customer profiles or restaurant records.
"""


from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.order_status import DEFAULT_STATUS, is_valid_status


# ============================================================
# Order Items
# ============================================================

class OrderItem(BaseModel):
    """
    Represent an individual menu item included in an order.

    Item information includes its identifier, name,
    description, quantity, unit price, and total price.

    Quantities must be positive, while monetary values
    must be non-negative.

    Prices are represented as stored values rather than
    computed fields, allowing the order to retain the
    amounts recorded when it was placed.
    """

    item_id: str
    name: str
    description: str

    quantity: int = Field(gt=0)
    unit_price: float = Field(ge=0)
    total_price: float = Field(ge=0)


# ============================================================
# Customer Information Snapshot
# ============================================================

class CustomerSnapshot(BaseModel):
    """
    Represent customer information associated with an order.

    The snapshot preserves the customer's name and optional
    address independently of the current customer profile.

    Subsequent profile updates therefore do not require
    historical order information to be modified.
    """

    name: str
    address: str | None = None


# ============================================================
# Restaurant Information Snapshot
# ============================================================

class RestaurantSnapshot(BaseModel):
    """
    Represent restaurant information associated with an order.

    The snapshot preserves the restaurant's name and optional
    address independently of the current restaurant record.

    This allows historical orders to retain relevant restaurant
    information even when its details are subsequently updated.
    """

    name: str
    address: str | None = None


# ============================================================
# Order Response
# ============================================================

class Order(BaseModel):
    """
    Represent a recorded customer order.

    Each order contains:
        - A unique order identifier.
        - Associated customer and restaurant identifiers.
        - A collection of purchased menu items.
        - Recorded subtotal and total values.
        - The current order status.
        - Optional customer and restaurant snapshots.

    New model instances default to a status of "placed"
    when no alternative status is supplied.

    The status must be one of the supported order statuses
    defined in app.core.order_status. Any other value, such
    as a misspelled or differently-cased status, is rejected.

    Customer and restaurant snapshots are optional, allowing
    the model to represent records without snapshot information.
    """

    id: str
    customer_id: str
    restaurant_id: int

    items: list[OrderItem]

    subtotal: float
    total: float

    status: str = DEFAULT_STATUS

    customer_snapshot: CustomerSnapshot | None = None
    restaurant_snapshot: RestaurantSnapshot | None = None

    @field_validator("status")
    @classmethod
    def status_must_be_supported(cls, value: str) -> str:
        """
        Reject order statuses that are not supported.

        Args:
            value: The status supplied for the order.

        Returns:
            The same status when it is supported.

        Raises:
            ValueError: If the status is not one of the
                supported order statuses.
        """

        if not is_valid_status(value):
            raise ValueError(f"Unsupported order status: {value}")

        return value


# ============================================================
# Order Status Response
# ============================================================

class OrderStatusResponse(BaseModel):
    """
    Represent the response of the order status endpoint.

    Only the order identifier and its current status are
    returned. Other order details, such as the customer
    identifier, are intentionally left out.
    """

    id: str
    status: str


# ============================================================
# Order Status Update Request
# ============================================================

class OrderStatusUpdate(BaseModel):
    """
    Represent a request to change an order's status.

    The requested status must be one of the supported order
    statuses. Whether the order may actually move to that
    status from its current one is decided separately by
    the order service.

    Additional fields are rejected.
    """

    model_config = ConfigDict(extra="forbid")

    status: str

    @field_validator("status")
    @classmethod
    def status_must_be_supported(cls, value: str) -> str:
        """
        Reject order statuses that are not supported.
        """

        if not is_valid_status(value):
            raise ValueError(f"Unsupported order status: {value}")

        return value

