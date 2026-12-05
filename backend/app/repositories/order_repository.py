
"""
Repository functions for order data persistence.

The order repository is responsible for:
    - Loading and saving order records.
    - Persisting newly created orders.
    - Retrieving individual orders by their identifiers.
    - Retrieving all orders associated with a customer.
    - Retrieving all orders associated with a restaurant.
    - Updating the status of a stored order.
    - Updating existing order records.

Orders are associated with customers and restaurants through
their customer_id and restaurant_id fields.

The repository handles storage and retrieval without
performing checkout calculations, order validation,
authorization, or HTTP request handling.

Order and delivery repositories share storage synchronization
to support coordinated order and delivery updates.

Optional storage paths allow tests to use isolated JSON
files without modifying the application's development data.
"""


import json

from pathlib import Path

from app.core.config import ORDERS_FILE
from app.core.persistence import (
    atomic_write_json,
    storage_transaction,
)


# ============================================================
# Order Data Loading and Persistence
# ============================================================

def load_orders(path: Path = ORDERS_FILE) -> list:
    """
    Load all order records from JSON storage.

    Args:
        path: Location of the orders JSON file.

    Returns:
        A list of dictionaries representing stored orders.

    Raises:
        FileNotFoundError: If the storage file does not exist.
        json.JSONDecodeError: If the file contains invalid JSON.

    Storage synchronization prevents reads from interfering
    with coordinated order and delivery updates.
    """

    with storage_transaction():
        with path.open(encoding="utf-8") as file:
            return json.load(file)


def save_orders(
    orders: list[dict],
    path: Path = ORDERS_FILE,
):
    """
    Persist the complete collection of order records.

    Args:
        orders: List of order dictionaries to save.
        path: Destination JSON file.

    This operation replaces the contents of the existing
    storage file with the supplied collection.

    Atomic file replacement protects existing records
    against incomplete serialization or writing.

    The caller is responsible for ensuring that records
    contain valid, JSON-serializable order information.
    """

    atomic_write_json(
        path,
        orders,
    )


# ============================================================
# Order Creation
# ============================================================

def create_order(
    order: dict,
    path: Path = ORDERS_FILE,
):
    """
    Persist a newly created order.

    Args:
        order: Dictionary containing the order information.
        path: Location of the orders JSON file.

    Returns:
        The newly persisted order dictionary.

    Order identifiers, customer and restaurant associations,
    item information, and calculated prices must be supplied
    by the caller.

    Loading, modification, and persistence occur within
    the same synchronized operation.
    """

    with storage_transaction():

        # Preserve existing orders when appending
        # the newly created order.
        orders = load_orders(path)

        orders.append(order)

        save_orders(
            orders,
            path,
        )

        return order


# ============================================================
# Individual Order Retrieval
# ============================================================

def load_order_by_id(
    order_id: str,
    path: Path = ORDERS_FILE,
):
    """
    Retrieve an individual order by its unique identifier.

    Args:
        order_id: Unique identifier of the requested order.
        path: Location of the orders JSON file.

    Returns:
        The matching order dictionary if found.
        Otherwise, None.

    This operation does not verify whether the requesting
    user is authorized to access the order.
    """

    orders = load_orders(path)

    for order in orders:
        if order["id"] == order_id:
            return order

    return None


# ============================================================
# Customer Order Retrieval
# ============================================================

def load_orders_by_customer(
    customer_id: str,
    path: Path = ORDERS_FILE,
):
    """
    Retrieve all orders associated with a specific customer.

    Args:
        customer_id: Unique identifier of the customer.
        path: Location of the orders JSON file.

    Returns:
        A list of order dictionaries associated with the
        supplied customer identifier.

        An empty list if no matching orders exist.

    The caller is responsible for verifying that the
    requesting user is authorized to access these records.
    """

    orders = load_orders(path)

    return [
        order
        for order in orders
        if order["customer_id"] == customer_id
    ]


# ============================================================
# Restaurant Order Retrieval
# ============================================================

def load_orders_by_restaurant(
    restaurant_id: int,
    path: Path = ORDERS_FILE,
):
    """
    Retrieve all orders associated with a specific restaurant.

    Args:
        restaurant_id: Identifier of the restaurant.
        path: Location of the orders JSON file.

    Returns:
        A list of order dictionaries for the restaurant.

        An empty list if no matching orders exist.

    The caller is responsible for verifying that the
    requesting user is authorized to access these records.
    """

    orders = load_orders(path)

    return [
        order
        for order in orders
        if order["restaurant_id"] == restaurant_id
    ]


# ============================================================
# Order Status Updates
# ============================================================

def update_order_status(
    order_id: str,
    status: str,
    path: Path = ORDERS_FILE,
):
    """
    Change the status of a stored order.

    Args:
        order_id: Unique identifier of the order to update.
        status: The new status to store.
        path: Location of the orders JSON file.

    Returns:
        The updated order dictionary.
        None if no matching order exists.

    Only the status field is modified. The repository does
    not check whether the change is allowed, which is the
    responsibility of the calling layer.
    """

    orders = load_orders(path)

    for order in orders:
        if order["id"] == order_id:
            order["status"] = status
            save_orders(orders, path)

            return order

    return None



# ============================================================
# Order Updates
# ============================================================

def update_order(
    order: dict,
    path: Path = ORDERS_FILE,
) -> dict | None:
    """
    Replace an existing order record.

    Args:
        order: Complete updated order dictionary.
        path: Location of the orders JSON file.

    Returns:
        The updated order dictionary if found.
        Otherwise, None.

    The caller must validate order status transitions,
    ownership, pricing, and other business requirements
    before persisting an updated record.

    Loading, modification, and persistence occur within
    the same synchronized operation.
    """

    with storage_transaction():
        orders = load_orders(path)

        for index, existing in enumerate(orders):

            if existing["id"] == order["id"]:

                # Replace only the matching order while
                # preserving unrelated order records.
                orders[index] = order

                save_orders(
                    orders,
                    path,
                )

                return order

        return None
