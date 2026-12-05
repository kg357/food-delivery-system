
"""
Tests for delivery status definitions and transitions.

These tests verify:
    - The default delivery status is pending.
    - Supported delivery statuses are recognized.
    - Unsupported delivery statuses are rejected.
    - Active and terminal statuses are correctly classified.
    - Valid delivery status transitions are permitted.
    - Invalid delivery status transitions are rejected.
    - Terminal deliveries cannot be reopened.

These tests exercise delivery status utilities independently
of API routes, services, and persistent storage.
"""


import pytest

from app.core.delivery_status import (
    ACTIVE_STATUSES,
    ASSIGNED,
    CANCELLED,
    DEFAULT_STATUS,
    DELIVERED,
    DELIVERY_STATUSES,
    OUT_FOR_DELIVERY,
    PENDING,
    TERMINAL_STATUSES,
    is_active_status,
    is_valid_status,
    is_valid_transition,
)


# ============================================================
# Expected Delivery Status Definitions
# ============================================================

# Define the expected statuses independently of the
# implementation so that unintended changes are detected.
EXPECTED_STATUSES = (
    "pending",
    "assigned",
    "out_for_delivery",
    "delivered",
    "cancelled",
)

EXPECTED_TRANSITIONS = {
    ("pending", "assigned"),
    ("pending", "cancelled"),
    ("assigned", "out_for_delivery"),
    ("assigned", "cancelled"),
    ("out_for_delivery", "delivered"),
}


# ============================================================
# Default Delivery Status
# ============================================================

def test_default_delivery_status_is_pending():
    """
    Verify that newly created deliveries default to pending.
    """

    assert DEFAULT_STATUS == PENDING
    assert DEFAULT_STATUS == "pending"


def test_supported_delivery_statuses():
    """
    Verify that all required delivery statuses are defined.
    """

    assert DELIVERY_STATUSES == EXPECTED_STATUSES


# ============================================================
# Delivery Status Validation
# ============================================================

@pytest.mark.parametrize(
    "status",
    EXPECTED_STATUSES,
)
def test_supported_delivery_status_is_valid(status):
    """
    Verify that every supported delivery status is accepted.
    """

    assert is_valid_status(status)


@pytest.mark.parametrize(
    "status",
    [
        None,
        123,
        True,
        [],
        {},
        "",
        "unknown",
        "Pending",
        " pending",
        "pending ",
        "canceled",
        "placed",
        "ready",
    ],
)
def test_unsupported_delivery_status_is_invalid(status):
    """
    Verify that unsupported values are rejected.

    Delivery status comparisons must be exact and must
    not accept unrelated order statuses.
    """

    assert not is_valid_status(status)


# ============================================================
# Active and Terminal Delivery Statuses
# ============================================================

def test_active_delivery_statuses():
    """
    Verify that only unfinished, non-cancelled deliveries
    are classified as active.
    """

    assert set(ACTIVE_STATUSES) == {
        PENDING,
        ASSIGNED,
        OUT_FOR_DELIVERY,
    }


def test_terminal_delivery_statuses():
    """
    Verify that completed and cancelled deliveries are
    classified as terminal.
    """

    assert set(TERMINAL_STATUSES) == {
        DELIVERED,
        CANCELLED,
    }


def test_active_and_terminal_statuses_are_distinct():
    """
    Verify that every supported status belongs to exactly
    one status classification.
    """

    active = set(ACTIVE_STATUSES)
    terminal = set(TERMINAL_STATUSES)

    assert active.isdisjoint(terminal)
    assert active | terminal == set(EXPECTED_STATUSES)


@pytest.mark.parametrize(
    "status",
    [
        PENDING,
        ASSIGNED,
        OUT_FOR_DELIVERY,
    ],
)
def test_active_delivery_status_is_recognized(status):
    """
    Verify that active delivery statuses are recognized.
    """

    assert is_active_status(status)


@pytest.mark.parametrize(
    "status",
    [
        DELIVERED,
        CANCELLED,
        None,
        "",
        "unknown",
    ],
)
def test_inactive_delivery_status_is_recognized(status):
    """
    Verify that terminal and unsupported statuses are
    not classified as active.
    """

    assert not is_active_status(status)


# ============================================================
# Delivery Status Transitions
# ============================================================

@pytest.mark.parametrize(
    "current_status",
    EXPECTED_STATUSES,
)
@pytest.mark.parametrize(
    "new_status",
    EXPECTED_STATUSES,
)
def test_delivery_status_transition(
    current_status,
    new_status,
):
    """
    Verify every combination of supported delivery statuses.

    Only explicitly permitted transitions should succeed.

    This includes rejecting skipped stages, backward
    transitions, repeated statuses, and attempts to
    reopen terminal deliveries.
    """

    expected = (
        current_status,
        new_status,
    ) in EXPECTED_TRANSITIONS

    assert is_valid_transition(
        current_status,
        new_status,
    ) == expected


@pytest.mark.parametrize(
    "current_status, new_status",
    [
        ("unknown", ASSIGNED),
        (PENDING, "unknown"),
        (None, ASSIGNED),
        (PENDING, None),
        ("", ""),
        ([], ASSIGNED),
        (PENDING, []),
    ],
)
def test_transition_with_unsupported_status(
    current_status,
    new_status,
):
    """
    Verify that transitions involving unsupported statuses
    are rejected rather than raising an exception.
    """

    assert not is_valid_transition(
        current_status,
        new_status,
    )
