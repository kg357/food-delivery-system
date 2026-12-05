
"""
Repository functions for order data persistence.

The order repository is responsible for:
    - Loading and saving order records.
    - Persisting newly created orders.
    - Retrieving individual orders by their identifiers.
    - Retrieving all orders associated with a customer.
    - Retrieving all orders associated with a restaurant.
    - Updating the status of a stored order.

Orders are associated with customers and restaurants through
their customer_id and restaurant_id fields.

The repository handles storage and retrieval without
performing checkout calculations, order validation,
authorization, or HTTP request handling.

Optional storage paths allow tests to use isolated JSON
files without modifying the application's development data.
"""


import json
from pathlib import Path

from app.core.config import ORDERS_FILE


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
    """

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

    The caller is responsible for ensuring that the records
    contain valid, JSON-serializable order information.
    """

    # Indentation keeps stored records human-readable
    # during development and debugging.
    with path.open("w", encoding="utf-8") as file:
        json.dump(orders, file, indent=4)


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

    The repository does not generate or validate these values.
    """

    # Load existing orders so that historical records are
    # preserved when the updated collection is saved.
    orders = load_orders(path)

    orders.append(order)

    # Persist the complete updated order collection.
    save_orders(orders, path)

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
        None if no matching order exists.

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

    # Include only orders associated with the requested customer.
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

