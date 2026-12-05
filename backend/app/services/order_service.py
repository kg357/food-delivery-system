
"""
Business logic for customer order retrieval.

The order service is responsible for:
    - Retrieving individual orders by their identifiers.
    - Retrieving all orders associated with a customer.
    - Retrieving the current status of an order.
    - Retrieving the orders placed with a restaurant.
    - Changing an order's status when the change is allowed.
    - Cancelling an order on a customer's behalf.
    - Deciding whether a customer owns an order.
    - Deciding which staff may manage an order.
    - Handling requests for nonexistent orders.

Order data retrieval is delegated to the order repository.

The service does not independently authenticate users or
verify order ownership. The calling layer is responsible
for enforcing the appropriate authorization requirements.
"""


from app.core.order_status import (
    CANCELLED,
    DEFAULT_STATUS,
    can_cancel,
    can_transition,
)
from app.core.roles import ADMIN, RESTAURANT_OWNER
from app.repositories.order_repository import (
    load_order_by_id,
    load_orders_by_customer,
    load_orders_by_restaurant,
    update_order_status as save_order_status,
)
from app.repositories.restaurant_repository import (
    load_restaurant_by_id,
)


# ============================================================
# Order Service Exceptions
# ============================================================

class InvalidStatusTransitionError(ValueError):
    """
    Indicate that an order cannot move to the requested status.

    The change may skip a step, go backwards, or try to change
    an order that is already delivered or cancelled.
    """

    pass


class OrderNotCancellableError(InvalidStatusTransitionError):
    """
    Indicate that an order is too far along to be cancelled.

    Only orders that have not started being prepared can be
    cancelled. This is a kind of invalid status change, so code
    that already handles InvalidStatusTransitionError handles it
    too, while callers that care can catch it on its own.
    """

    pass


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


# ============================================================
# Order Status Updates
# ============================================================

def update_order_status(order_id: str, new_status: str) -> dict:
    """
    Change an order's status if the change is allowed.

    Args:
        order_id: Unique identifier of the order to update.
        new_status: The status the order should move to.

    Returns:
        A dictionary containing the order's "id" and its
        new "status".

    Raises:
        ValueError: If the order does not exist.
        InvalidStatusTransitionError: If the order cannot move
            from its current status to the requested one.

    The allowed changes are defined in app.core.order_status.
    When a change is rejected nothing is saved. Only the
    status of the order is modified.

    The caller is responsible for verifying that the
    requesting user is authorized to update the order.
    """

    order = get_order(order_id)
    current = order["status"]

    if not can_transition(current, new_status):
        raise InvalidStatusTransitionError(
            f"Cannot change an order from {current} "
            f"to {new_status}"
        )

    updated = save_order_status(order_id, new_status)

    return {"id": updated["id"], "status": updated["status"]}


# ============================================================
# Order Cancellation
# ============================================================

def customer_owns_order(order: dict, user: dict) -> bool:
    """
    Return whether a customer placed an order.

    Args:
        order: The order dictionary.
        user: The authenticated user's account information.

    Returns:
        True only if the order belongs to this user. Every
        other user gets False, so one customer can never act on
        another customer's order.
    """

    return order["customer_id"] == user["id"]


def cancel_order(order_id: str) -> dict:
    """
    Cancel an order and save its new status.

    Args:
        order_id: Unique identifier of the order to cancel.

    Returns:
        A dictionary containing the order's "id" and its new
        "status", which is "cancelled".

    Raises:
        ValueError: If the order does not exist.
        OrderNotCancellableError: If the order has already
            started being prepared, or is delivered or already
            cancelled.

    Cancelling is a status change, so only the status is
    modified and the order stays in storage with all of its
    other details. When the order is not eligible, nothing is
    saved.

    The caller is responsible for verifying that the requesting
    user owns the order (see customer_owns_order).
    """

    order = get_order(order_id)
    current = order["status"]

    if not can_cancel(current):
        readable = current.replace("_", " ")

        raise OrderNotCancellableError(
            f"Order cannot be cancelled because it is {readable}"
        )

    return update_order_status(order_id, CANCELLED)


# ============================================================
# Staff Access to Orders
# ============================================================

def staff_can_manage_order(order: dict, user: dict) -> bool:
    """
    Return whether a staff member may manage an order.

    Args:
        order: The order dictionary.
        user: The authenticated user's account information.

    Returns:
        True for an admin, and for the restaurant owner whose
        restaurant the order was placed with. False for every
        other user, including owners of other restaurants and
        orders whose restaurant no longer exists.
    """

    if user["role"] == ADMIN:
        return True

    if user["role"] != RESTAURANT_OWNER:
        return False

    restaurant = load_restaurant_by_id(order["restaurant_id"])

    return (
        restaurant is not None
        and restaurant["owner_id"] == user["id"]
    )


# ============================================================
# Restaurant Order Retrieval
# ============================================================

def get_orders_by_restaurant(restaurant_id: int) -> list:
    """
    Retrieve all orders placed with a restaurant.

    Args:
        restaurant_id: Identifier of the restaurant.

    Returns:
        A list of order dictionaries for the restaurant, each
        with a status. An empty list if there are none.

    The caller is responsible for verifying that the requesting
    user may see this restaurant's orders.
    """

    return [
        _with_default_status(order)
        for order in load_orders_by_restaurant(restaurant_id)
    ]


def can_view_restaurant_orders(
    restaurant_id: int,
    user: dict,
) -> bool | None:
    """
    Decide whether a staff member may see a restaurant's orders.

    Args:
        restaurant_id: Identifier of the restaurant.
        user: The authenticated user's account information.

    Returns:
        None if the restaurant does not exist. Otherwise True
        for an admin or the restaurant's owner, and False for
        everyone else.
    """

    restaurant = load_restaurant_by_id(restaurant_id)

    if restaurant is None:
        return None

    if user["role"] == ADMIN:
        return True

    return (
        user["role"] == RESTAURANT_OWNER
        and restaurant["owner_id"] == user["id"]
    )

