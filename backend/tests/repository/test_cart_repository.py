
"""
Tests for the shopping cart repository layer.

The cart repository is responsible for loading, modifying,
and persisting customer shopping carts in JSON storage.

These tests verify:
    - Cart persistence across repository instances.
    - Exclusion of computed fields from persistent storage.
    - Preservation of one cart per customer during
      concurrent creation requests.
    - Preservation of existing data when atomic file
      replacement fails.
    - Cleanup of temporary files after unsuccessful writes.

All tests use temporary JSON files to avoid modifying
the application's development cart data.

Concurrent operations and simulated storage failures are
used to verify the repository's data integrity protections.
"""


import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.repositories.cart_repository import CartRepository
from app.schemas.cart import Cart


# ============================================================
# Shopping Cart Persistence
# ============================================================

def test_cart_survives_repository_recreation(tmp_path):
    """
    Verify that a persisted cart survives repository recreation.

    A new repository instance using the same storage file
    must retrieve the previously persisted cart.

    Computed cart fields should not be written to JSON storage
    because they can be recalculated from the stored cart data.
    """

    # Initialize a repository using isolated temporary storage.
    path = tmp_path / "carts.json"
    repository = CartRepository(path)

    # No cart should exist before one has been created.
    assert repository.get("customer-1") is None

    cart = Cart(
        id="cart-1",
        customer_id="customer-1",
    )

    # Persist the newly created shopping cart.
    repository.change(
        "customer-1",
        lambda existing: cart,
    )

    # Create a separate repository instance to confirm that
    # the cart is retrieved from persistent storage.
    assert CartRepository(path).get("customer-1") == cart

    # Verify that the dynamically calculated subtotal is
    # excluded from the underlying JSON record.
    assert "subtotal" not in json.loads(
        path.read_text()
    )["customer-1"]


# ============================================================
# Concurrent Shopping Cart Creation
# ============================================================

def test_concurrent_creates_keep_one_cart_per_customer(tmp_path):
    """
    Verify that concurrent requests do not create duplicate carts.

    Multiple repository instances attempt to retrieve or create
    a cart for the same customer using a shared storage file.

    Each creation attempt supplies a different potential cart
    identifier.

    The repository's file locking mechanism should ensure that
    all successful operations return the same cart and that
    storage contains only one record for the customer.
    """

    path = tmp_path / "carts.json"

    def create(index):
        """
        Retrieve or initialize the customer's shopping cart.

        Args:
            index: Unique number used to construct a potential
                cart identifier for this creation attempt.

        Returns:
            The existing or newly initialized shopping cart.

        Each operation uses a separate repository instance
        connected to the same temporary storage file.
        """

        return CartRepository(path).change(
            "customer-1",
            lambda cart: cart or Cart(
                id=f"cart-{index}",
                customer_id="customer-1",
            ),
        )

    # Execute sixteen creation attempts using up to eight
    # concurrent worker threads.
    with ThreadPoolExecutor(max_workers=8) as workers:
        carts = list(
            workers.map(create, range(16))
        )

    # All creation attempts must return carts with the same ID.
    assert len({cart.id for cart in carts}) == 1

    # Persistent storage must contain only one customer entry.
    assert set(
        json.loads(path.read_text())
    ) == {"customer-1"}


# ============================================================
# Storage Failure Recovery
# ============================================================

def test_failed_replace_preserves_existing_data(
    tmp_path,
    monkeypatch,
):
    """
    Verify that an unsuccessful file replacement preserves data.

    An existing cart is persisted before simulating a failure
    during the repository's atomic file replacement operation.

    The repository must propagate the storage exception,
    preserve the original JSON file, and remove temporary
    files created during the unsuccessful save operation.
    """

    path = tmp_path / "carts.json"
    repository = CartRepository(path)

    cart = Cart(
        id="cart-1",
        customer_id="customer-1",
    )

    # Establish existing persistent data before introducing
    # the simulated storage failure.
    repository.change(
        "customer-1",
        lambda existing: cart,
    )

    # Record the exact file contents and directory entries
    # so they can be compared after the failed operation.
    original = path.read_bytes()
    original_files = set(tmp_path.iterdir())

    def fail_replace(self, target):
        """
        Simulate an unsuccessful atomic file replacement.

        Raises:
            OSError: Whenever file replacement is attempted.
        """

        raise OSError("Could not replace file")

    # Temporarily replace the pathlib replacement operation
    # to simulate a failure during repository persistence.
    monkeypatch.setattr(
        type(path),
        "replace",
        fail_replace,
    )

    # Attempt to persist another customer's cart and verify
    # that the simulated storage exception is propagated.
    with pytest.raises(OSError, match="Could not replace file"):
        repository.change(
            "customer-2",
            lambda existing: Cart(
                id="cart-2",
                customer_id="customer-2",
            ),
        )

    # Confirm that the original storage file remains unchanged.
    assert path.read_bytes() == original

    # Confirm that the failed save did not leave additional
    # temporary files in the test directory.
    assert set(tmp_path.iterdir()) == original_files
