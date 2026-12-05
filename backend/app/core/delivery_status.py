
"""
Delivery status definitions used throughout the backend.

This module defines:
    - Supported delivery statuses.
    - The initial status of newly created deliveries.
    - Active and terminal delivery statuses.
    - Permitted delivery status transitions.

Centralizing these definitions ensures consistent delivery
validation across schemas, services, and API routes.
"""


# ============================================================
# Supported Delivery Statuses
# ============================================================

PENDING = "pending"
ASSIGNED = "assigned"
OUT_FOR_DELIVERY = "out_for_delivery"
DELIVERED = "delivered"
CANCELLED = "cancelled"

DELIVERY_STATUSES = (
    PENDING,
    ASSIGNED,
    OUT_FOR_DELIVERY,
    DELIVERED,
    CANCELLED,
)

DEFAULT_STATUS = PENDING

ACTIVE_STATUSES = (
    PENDING,
    ASSIGNED,
    OUT_FOR_DELIVERY,
)

TERMINAL_STATUSES = (
    DELIVERED,
    CANCELLED,
)


# ============================================================
# Permitted Delivery Status Transitions
# ============================================================

VALID_TRANSITIONS = {
    PENDING: (ASSIGNED, CANCELLED),
    ASSIGNED: (OUT_FOR_DELIVERY, CANCELLED),
    OUT_FOR_DELIVERY: (DELIVERED,),
    DELIVERED: (),
    CANCELLED: (),
}


# ============================================================
# Status Validation
# ============================================================

def is_valid_status(value: object) -> bool:
    """
    Return whether a value is a supported delivery status.

    Args:
        value: Value to validate.

    Returns:
        True if the value is a supported status string.
        Otherwise, False.
    """
    return (
        isinstance(value, str)
        and value in DELIVERY_STATUSES
    )


def is_active_status(value: object) -> bool:
    """
    Return whether a delivery status represents an
    active delivery.
    """
    return (
        isinstance(value, str)
        and value in ACTIVE_STATUSES
    )


def is_valid_transition(
    current_status: str,
    new_status: str,
) -> bool:
    """
    Determine whether a delivery may transition between
    the supplied statuses.

    Args:
        current_status: Current delivery status.
        new_status: Requested delivery status.

    Returns:
        True if the transition is permitted.
        Otherwise, False.

    Additional business requirements, such as driver
    assignment and order eligibility, are validated
    by the delivery service.
    """
    if not is_valid_status(current_status):
        return False

    return new_status in VALID_TRANSITIONS[current_status]
