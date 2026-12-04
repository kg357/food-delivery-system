
"""
Automated tests for the shared order status definitions.

These tests confirm that:
    - Every expected status is supported.
    - New orders start as "placed".
    - Status values can be checked with is_valid_status.
    - Misspelled, differently-cased, or non-string values
      are rejected.
"""


import pytest

from app.core.order_status import (
    DEFAULT_STATUS,
    ORDER_STATUSES,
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
