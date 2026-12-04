
"""
Order status definitions used throughout the backend.

An order moves through a small set of named stages, from the
moment a customer places it until it is delivered or cancelled.
This module is the single place where those stages are defined.

Importing these constants instead of typing status strings by
hand keeps every feature (viewing a status, staff updates,
customer cancellation, and delivery) in agreement about which
statuses exist, and prevents typos such as "cancelled" versus
"canceled" from silently creating a new, invalid status.
"""


# ============================================================
# Supported Order Statuses
# ============================================================

PLACED = "placed"
CONFIRMED = "confirmed"
PREPARING = "preparing"
READY = "ready"
OUT_FOR_DELIVERY = "out_for_delivery"
DELIVERED = "delivered"
CANCELLED = "cancelled"

# Every supported status, listed in the order an order
# normally moves through them.
ORDER_STATUSES = (
    PLACED,
    CONFIRMED,
    PREPARING,
    READY,
    OUT_FOR_DELIVERY,
    DELIVERED,
    CANCELLED,
)

# Every new order starts with this status.
DEFAULT_STATUS = PLACED


# ============================================================
# Status Validation
# ============================================================

def is_valid_status(value: object) -> bool:
    """
    Return whether a value is a supported order status.

    Args:
        value: The value to check.

    Returns:
        True if the value is exactly one of the supported
        status strings, otherwise False. Anything that is not
        a string, such as None or a number, is not valid.

    The comparison is exact: "Placed" and " placed" are not
    valid, because statuses are stored and compared as
    lowercase strings.
    """

    return isinstance(value, str) and value in ORDER_STATUSES
