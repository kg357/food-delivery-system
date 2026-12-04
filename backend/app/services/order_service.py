
"""
Business logic for customer order retrieval.

The order service is responsible for:
    - Retrieving individual orders by their identifiers.
    - Retrieving all orders associated with a customer.
    - Retrieving the current status of an order.
    - Handling requests for nonexistent orders.

Order data retrieval is delegated to the order repository.

The service does not independently authenticate users or
verify order ownership. The calling layer is responsible
for enforcing the appropriate authorization requirements.
"""


from app.core.order_status import DEFAULT_STATUS
from app.repositories.order_repository import (
    load_order_by_id,
    load_orders_by_customer,
)


# ============================================================
# Default Status for Older Orders
# ============================================================

def _with_default_status(order: dict) -> dict:
    """
    Return an order that always contains a status.

    Args:
        order: An order dictionary read from storage.

    Returns:
        The order unchanged if it already has a status.
        Otherwise a copy of the order with the default
        "placed" status added.

    Orders saved before statuses existed have no status field.
    Treating a missing status as "placed" lets those orders
    behave like new orders. A copy is returned so the stored
    record is never modified by simply reading it.
    """

    if "status" in order:
        return order

    return {**order, "status": DEFAULT_STATUS}


# ============================================================
# Individual Order Retrieval
# ============================================================

def get_order(order_id: str):
    """
    Retrieve an individual order by its unique identifier.

    Args:
        order_id: Unique identifier of the requested order.

    Returns:
        A dictionary representing the requested order.

    Raises:
        ValueError: If the requested order does not exist.

    The repository returns None when an order cannot be found.
    The service converts this result into an exception so
    the calling layer can handle the missing resource.
    """

    order = load_order_by_id(order_id)

    if order is None:
        raise ValueError("Order not found")

    return _with_default_status(order)


# ============================================================
# Customer Order Retrieval
# ============================================================

def get_orders_by_customer(customer_id: str):
    """
    Retrieve all orders associated with a specific customer.

    Args:
        customer_id: Unique identifier of the customer whose
            orders are being requested.

    Returns:
        A list of order dictionaries associated with the
        supplied customer identifier.

        An empty list if the customer has no recorded orders.

    The caller is responsible for verifying that the requesting
    user is authorized to access the customer's order history.
    """

    return [
        _with_default_status(order)
        for order in load_orders_by_customer(customer_id)
    ]


# ============================================================
# Order Status Retrieval
# ============================================================

def get_order_status(order_id: str) -> dict:
    """
    Retrieve the current status of an order.

    Args:
        order_id: Unique identifier of the requested order.

    Returns:
        A dictionary containing the order's "id", its
        "customer_id", and its current "status".

    Raises:
        ValueError: If the requested order does not exist.

    The customer identifier is included so the calling layer
    can verify that the requesting user owns the order. The
    caller should not return it to the client.

    Orders saved before statuses existed are reported as
    "placed".
    """

    order = get_order(order_id)

    return {
        "id": order["id"],
        "customer_id": order["customer_id"],
        "status": order["status"],
    }
