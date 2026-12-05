
"""
Utilities for generating unique application identifiers.

Restaurant IDs are positive integers that do not conflict
with IDs already present in restaurant storage.

Owner, order, cart, and customer IDs are generated as UUID
strings, providing identifiers that are extremely unlikely
to collide.

Owner, order, delivery, cart, and customer IDs are
generated as UUID strings, providing identifiers that
are extremely unlikely to collide.
"""


from uuid import uuid4


# ============================================================
# Restaurant ID Generation
# ============================================================

def generate_restaurant_id(restaurants: list[dict]) -> int:
    """
    Generate an unused restaurant ID.

    Args:
        restaurants: Existing restaurant records, each containing
            an integer 'id' field.

    Returns:
        The smallest positive integer that is not already assigned
        to an existing restaurant.
    """

    # Collect existing IDs in a set for efficient membership checks.
    existing_ids = {
        restaurant["id"]
        for restaurant in restaurants
    }

    new_id = 1

    # Skip IDs that are already assigned to restaurants.
    while new_id in existing_ids:
        new_id += 1

    return new_id


# ============================================================
# Owner ID Generation
# ============================================================

def generate_owner_id() -> str:
    """
    Generate a unique owner identifier.

    Returns:
        A UUID version 4 represented as a string.
    """
    return str(uuid4())


# ============================================================
# Order ID Generation
# ============================================================

def generate_order_id() -> str:
    """
    Generate a unique order identifier.

    Returns:
        A UUID version 4 represented as a string.
    """
    return str(uuid4())


# ============================================================
# Delivery ID Generation
# ============================================================

def generate_delivery_id() -> str:
    """
    Generate a unique delivery identifier.

    Returns:
        A UUID version 4 represented as a string.
    """
    return str(uuid4())


# ============================================================
# Cart ID Generation
# ============================================================

def generate_cart_id() -> str:
    """
    Generate a unique identifier for a new active cart.

    Returns:
        A UUID version 4 represented as a string.
    """
    return str(uuid4())


# ============================================================
# Customer ID Generation
# ============================================================

def generate_customer_id() -> str:
    """
    Generate a unique customer identifier.

    Returns:
        A UUID version 4 represented as a string.
    """
    return str(uuid4())