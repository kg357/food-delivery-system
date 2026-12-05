
"""
Automated tests for the shared order status definitions.

These tests confirm that:
    - Every expected status is supported.
    - New orders start as "placed".
    - Status values can be checked with is_valid_status.
    - Only placed and confirmed orders can be cancelled.
    - Misspelled, differently-cased, or non-string values
      are rejected.
"""


import pytest

from app.core.order_status import (
    ALLOWED_TRANSITIONS,
    DEFAULT_STATUS,
    FINAL_STATUSES,
    CANCELLABLE_STATUSES,
    ORDER_STATUSES,
    allowed_next_statuses,
    can_cancel,
    can_transition,
    is_valid_status,
)


def test_supported_statuses_are_the_expected_set():
    assert set(ORDER_STATUSES) == {
        "placed",
        "confirmed",
        "preparing",
        "ready",
        "out_for_delivery",
        "delivered",
        "cancelled",
    }


def test_statuses_have_no_duplicates():
    assert len(ORDER_STATUSES) == len(set(ORDER_STATUSES))


def test_new_orders_start_as_placed():
    assert DEFAULT_STATUS == "placed"


def test_default_status_is_a_supported_status():
    assert DEFAULT_STATUS in ORDER_STATUSES


@pytest.mark.parametrize("status", ORDER_STATUSES)
def test_every_supported_status_is_valid(status):
    assert is_valid_status(status) is True


@pytest.mark.parametrize(
    "value",
    [
        "canceled",        # US spelling is not our spelling
        "Placed",          # wrong case
        " placed",         # stray space
        "",                # empty string
        "banana",          # unknown word
        None,              # not a string
        3,                 # not a string
    ],
)
def test_unsupported_values_are_not_valid(value):
    assert is_valid_status(value) is False


# ============================================================
# Status Transitions
# ============================================================

VALID_TRANSITIONS = [
    ("placed", "confirmed"),
    ("placed", "cancelled"),
    ("confirmed", "preparing"),
    ("confirmed", "cancelled"),
    ("preparing", "ready"),
    ("ready", "out_for_delivery"),
    ("out_for_delivery", "delivered"),
]


def test_every_status_has_a_transition_entry():
    assert set(ALLOWED_TRANSITIONS) == set(ORDER_STATUSES)


@pytest.mark.parametrize("current, new", VALID_TRANSITIONS)
def test_allowed_transitions_are_accepted(current, new):
    assert can_transition(current, new) is True


@pytest.mark.parametrize("current", ORDER_STATUSES)
@pytest.mark.parametrize("new", ORDER_STATUSES)
def test_only_the_listed_transitions_are_allowed(current, new):
    """
    Check all 49 pairs of statuses against the expected list.
    """

    expected = (current, new) in VALID_TRANSITIONS

    assert can_transition(current, new) is expected


def test_skipping_a_step_is_not_allowed():
    assert can_transition("placed", "preparing") is False
    assert can_transition("confirmed", "ready") is False
    assert can_transition("preparing", "delivered") is False


def test_going_backwards_is_not_allowed():
    assert can_transition("ready", "preparing") is False
    assert can_transition("delivered", "out_for_delivery") is False


def test_staying_on_the_same_status_is_not_allowed():
    for status in ORDER_STATUSES:
        assert can_transition(status, status) is False


@pytest.mark.parametrize("status", FINAL_STATUSES)
def test_final_statuses_cannot_change(status):
    assert allowed_next_statuses(status) == ()


def test_orders_cannot_be_cancelled_once_preparing():
    for status in ("preparing", "ready", "out_for_delivery"):
        assert can_transition(status, "cancelled") is False


def test_unsupported_values_have_no_transitions():
    assert allowed_next_statuses("banana") == ()
    assert can_transition("banana", "placed") is False
    assert can_transition("placed", "banana") is False
    assert can_transition(None, "placed") is False


def test_only_placed_and_confirmed_orders_are_cancellable():
    assert set(CANCELLABLE_STATUSES) == {"placed", "confirmed"}


@pytest.mark.parametrize("status", ["placed", "confirmed"])
def test_orders_that_have_not_started_preparing_can_be_cancelled(status):
    assert can_cancel(status) is True


@pytest.mark.parametrize(
    "status",
    ["preparing", "ready", "out_for_delivery", "delivered", "cancelled"],
)
def test_orders_that_have_started_preparing_cannot_be_cancelled(status):
    assert can_cancel(status) is False


def test_unsupported_values_cannot_be_cancelled():
    assert can_cancel("banana") is False
    assert can_cancel("") is False
    assert can_cancel(None) is False


def test_cancellation_rule_matches_the_shared_transitions():
    for status in ORDER_STATUSES:
        allowed = ALLOWED_TRANSITIONS[status]

        assert can_cancel(status) is ("cancelled" in allowed)
