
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


# ============================================================
# Status Transitions
# ============================================================

# For each status, the statuses an order may move to next.
#
# An order normally moves forward one step at a time:
#     placed -> confirmed -> preparing -> ready
#            -> out_for_delivery -> delivered
#
# Orders that have not started preparing yet (placed or
# confirmed) may also be cancelled. Delivered and cancelled
# orders are final, so nothing may follow them.
ALLOWED_TRANSITIONS = {
    PLACED: (CONFIRMED, CANCELLED),
    CONFIRMED: (PREPARING, CANCELLED),
    PREPARING: (READY,),
    READY: (OUT_FOR_DELIVERY,),
    OUT_FOR_DELIVERY: (DELIVERED,),
    DELIVERED: (),
    CANCELLED: (),
}

# Statuses that can never change again.
FINAL_STATUSES = (DELIVERED, CANCELLED)


def allowed_next_statuses(current: str) -> tuple:
    """
    Return the statuses an order may move to from a status.

    Args:
        current: The order's current status.

    Returns:
        A tuple of the statuses that may follow the current
        one. The tuple is empty for final statuses and for
        values that are not supported statuses.
    """

    return ALLOWED_TRANSITIONS.get(current, ())


def can_transition(current: str, new: str) -> bool:
    """
    Return whether an order may move from one status to another.

    Args:
        current: The order's current status.
        new: The status being requested.

    Returns:
        True only if the change is one of the allowed steps.
        Skipping a step, going backwards, staying on the same
        status, or changing a final status all return False.
    """

    return new in allowed_next_statuses(current)


# ============================================================
# Customer Cancellation
# ============================================================

# The statuses an order can still be cancelled from.
#
# This is worked out from ALLOWED_TRANSITIONS instead of being
# typed out again, so cancellation can never disagree with the
# staff status rules. Today it is "placed" and "confirmed".
CANCELLABLE_STATUSES = tuple(
    status
    for status in ORDER_STATUSES
    if can_transition(status, CANCELLED)
)


def can_cancel(status: str) -> bool:
    """
    Return whether an order with this status can be cancelled.

    Args:
        status: The order's current status.

    Returns:
        True only for orders that have not started being
        prepared. Preparing, ready, out for delivery, delivered
        and already cancelled orders return False, as does any
        value that is not a supported status.
    """

    return can_transition(status, CANCELLED)
