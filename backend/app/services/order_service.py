
"""
Business logic for customer order retrieval.

The order service is responsible for:
    - Retrieving individual orders by their identifiers.
    - Retrieving all orders associated with a customer.
    - Handling requests for nonexistent orders.

Order data retrieval is delegated to the order repository.

The service does not independently authenticate users or
verify order ownership. The calling layer is responsible
for enforcing the appropriate authorization requirements.
"""


from app.repositories.order_repository import (
    load_order_by_id,
    load_orders_by_customer,
)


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

    return order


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

    return load_orders_by_customer(customer_id)
