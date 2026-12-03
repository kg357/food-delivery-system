
"""
Tests for the shopping cart service layer.

These tests verify:
    - Customer-specific cart initialization.
    - Stable cart identifiers.
    - Cart ownership and account authorization.
    - Cart item addition and quantity accumulation.
    - Cart item quantity updates.
    - Individual item removal and cart clearing.
    - Restaurant and menu item validation.
    - Menu item availability restrictions.
    - Single-restaurant cart restrictions.
    - Accurate monetary calculations.
    - Rejection of invalid catalog prices.
    - Maximum quantity restrictions.
    - Preservation of cart contents after rejected operations.
    - Concurrent cart modification safety.

The actual cart service and repository implementations
are used with isolated temporary JSON storage.

Authentication contexts are constructed explicitly so
cart-specific authorization can be tested independently
of token validation and HTTP request handling.
"""


import json
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from uuid import UUID

import pytest

from app.repositories.cart_repository import CartRepository
from app.schemas.cart import (
    MAX_QUANTITY,
    CartItemCreate,
    CartQuantityUpdate,
)
from app.services.cart_service import (
    CartConflict,
    CartForbidden,
    CartNotFound,
)


# ============================================================
# Test Constants
# ============================================================

CUSTOMER_ID = "alice"

CUSTOMER = {
    "id": CUSTOMER_ID,
    "role": "customer",
    "active": True,
}

BURGER = CartItemCreate(
    restaurant_id=1,
    item_id="item-a",
    quantity=2,
)


# ============================================================
# Test Fixtures
# ============================================================

@pytest.fixture
def service(isolated_cart_service):
    """
    Provide a cart service using isolated temporary storage.

    The shared isolated_cart_service fixture supplies a
    CartRepository and temporary restaurant and menu files.

    Existing tests use the actual service and repository
    implementations without accessing development data.
    """

    return isolated_cart_service


# ============================================================
# Cart Initialization
# ============================================================

def test_get_or_create_returns_stable_customer_specific_cart(
    service,
):
    """
    Verify that each customer receives an independent cart.

    Repeated retrieval for the same customer must return
    the existing cart rather than initialize another one.

    Newly created carts should have a version 4 UUID,
    no associated restaurant, no items, and a zero total.
    """

    first = service.get_or_create(
        CUSTOMER_ID,
        CUSTOMER,
    )

    other = service.get_or_create(
        "bob",
        {
            **CUSTOMER,
            "id": "bob",
        },
    )

    assert service.get_or_create(
        CUSTOMER_ID,
        CUSTOMER,
    ) == first

    assert UUID(first.id).version == 4

    assert first.id != other.id
    assert first.customer_id == CUSTOMER_ID
    assert other.customer_id == "bob"

    assert first.restaurant_id is None
    assert first.items == []
    assert first.total == Decimal("0.00")


# ============================================================
# Cart Authorization
# ============================================================

@pytest.mark.parametrize(
    "user",
    [
        {
            **CUSTOMER,
            "id": "bob",
        },
        {
            **CUSTOMER,
            "active": False,
        },
        {
            **CUSTOMER,
            "role": "restaurant_owner",
        },
    ],
    ids=[
        "different-customer",
        "inactive-customer",
        "incorrect-role",
    ],
)
def test_invalid_customer_cannot_create_or_modify_cart(
    service,
    user,
):
    """
    Verify that unauthorized users cannot access carts.

    Cart access requires:
        - A matching customer identifier.
        - An active account.
        - The customer role.

    Unauthorized users must not initialize a new cart
    or modify an existing customer's cart.
    """

    # Verify that unauthorized retrieval cannot initialize
    # a shopping cart.
    with pytest.raises(CartForbidden):
        service.get_or_create(
            CUSTOMER_ID,
            user,
        )

    assert service.repository.get(
        CUSTOMER_ID
    ) is None

    # Initialize the cart using the authorized customer.
    original = service.get_or_create(
        CUSTOMER_ID,
        CUSTOMER,
    )

    # Verify that unauthorized modifications are rejected.
    with pytest.raises(CartForbidden):
        service.add(
            CUSTOMER_ID,
            user,
            BURGER,
        )

    assert service.repository.get(
        CUSTOMER_ID
    ) == original


# ============================================================
# Missing Shopping Carts
# ============================================================

@pytest.mark.parametrize(
    "operation",
    [
        "add",
        "update",
        "remove",
        "clear",
    ],
)
def test_cart_mutations_require_an_existing_cart(
    service,
    operation,
):
    """
    Verify that modifications require an existing cart.

    Cart initialization is handled explicitly through
    get_or_create().

    Modification operations must not implicitly create
    a cart when no active cart exists.
    """

    with pytest.raises(
        CartNotFound,
        match="Active cart",
    ):
        if operation == "add":
            service.add(
                CUSTOMER_ID,
                CUSTOMER,
                BURGER,
            )

        elif operation == "update":
            service.update_quantity(
                CUSTOMER_ID,
                CUSTOMER,
                "item-a",
                CartQuantityUpdate(quantity=1),
            )

        elif operation == "remove":
            service.remove(
                CUSTOMER_ID,
                CUSTOMER,
                "item-a",
            )

        elif operation == "clear":
            service.clear(
                CUSTOMER_ID,
                CUSTOMER,
            )

    assert service.repository.get(
        CUSTOMER_ID
    ) is None


# ============================================================
# Shopping Cart Lifecycle
# ============================================================

def test_add_update_remove_and_clear(service):
    """
    Verify the complete shopping cart lifecycle.

    Successive operations must preserve cart identity
    while correctly modifying quantities, monetary totals,
    and the associated restaurant.

    Removing the final item or clearing the cart should
    restore the original empty cart state.
    """

    original = service.get_or_create(
        CUSTOMER_ID,
        CUSTOMER,
    )

    # --------------------------------------------------------
    # Item Addition and Quantity Accumulation
    # --------------------------------------------------------

    service.add(
        CUSTOMER_ID,
        CUSTOMER,
        BURGER,
    )

    cart = service.add(
        CUSTOMER_ID,
        CUSTOMER,
        BURGER,
    )

    # Adding an existing menu item should increase its
    # quantity rather than create a duplicate cart item.
    assert len(cart.items) == 1
    assert cart.items[0].quantity == 4
    assert cart.restaurant_id == 1

    assert (
        cart.subtotal
        == cart.total
        == Decimal("40.00")
    )

    # --------------------------------------------------------
    # Quantity Updates
    # --------------------------------------------------------

    cart = service.update_quantity(
        CUSTOMER_ID,
        CUSTOMER,
        "item-a",
        CartQuantityUpdate(quantity=3),
    )

    assert cart.items[0].quantity == 3
    assert cart.total == Decimal("30.00")

    # --------------------------------------------------------
    # Individual Item Removal
    # --------------------------------------------------------

    service.add(
        CUSTOMER_ID,
        CUSTOMER,
        CartItemCreate(
            restaurant_id=1,
            item_id="item-b",
        ),
    )

    cart = service.remove(
        CUSTOMER_ID,
        CUSTOMER,
        "item-a",
    )

    # The restaurant association remains while another
    # item belonging to that restaurant is present.
    assert cart.restaurant_id == 1
    assert cart.total == Decimal("5.00")

    # Removing the final item restores the empty cart.
    assert service.remove(
        CUSTOMER_ID,
        CUSTOMER,
        "item-b",
    ) == original

    # --------------------------------------------------------
    # Cart Clearing
    # --------------------------------------------------------

    # An empty cart may accept an item from a different
    # restaurant because its former association was removed.
    service.add(
        CUSTOMER_ID,
        CUSTOMER,
        CartItemCreate(
            restaurant_id=2,
            item_id="item-c",
        ),
    )

    assert service.clear(
        CUSTOMER_ID,
        CUSTOMER,
    ) == original


# ============================================================
# Catalog Validation
# ============================================================

@pytest.mark.parametrize(
    (
        "restaurant_id",
        "item_id",
        "exception",
        "message",
    ),
    [
        (
            99,
            "item-a",
            CartNotFound,
            "Restaurant",
        ),
        (
            1,
            "item-c",
            CartNotFound,
            "Menu item",
        ),
        (
            1,
            "item-b",
            CartConflict,
            "unavailable",
        ),
        (
            1,
            "missing-item",
            CartNotFound,
            "Menu item",
        ),
    ],
    ids=[
        "missing-restaurant",
        "incorrect-item-association",
        "unavailable-item",
        "missing-menu-item",
    ],
)
def test_add_rejects_invalid_catalog_requests(
    service,
    menu_data,
    restaurant_id,
    item_id,
    exception,
    message,
):
    """
    Verify that cart additions validate current catalog data.

    Invalid requests include missing restaurants, missing
    menu items, incorrect restaurant associations, and
    unavailable menu items.

    Rejected additions must preserve existing cart contents.
    """

    # Mark the fries as unavailable in the temporary menu.
    menu_data[1]["available"] = False

    service.menu_items_path.write_text(
        json.dumps(menu_data),
        encoding="utf-8",
    )

    original = service.get_or_create(
        CUSTOMER_ID,
        CUSTOMER,
    )

    with pytest.raises(
        exception,
        match=message,
    ):
        service.add(
            CUSTOMER_ID,
            CUSTOMER,
            CartItemCreate(
                restaurant_id=restaurant_id,
                item_id=item_id,
            ),
        )

    assert service.repository.get(
        CUSTOMER_ID
    ) == original


# ============================================================
# Restaurant Consistency
# ============================================================

def test_cart_rejects_items_from_another_restaurant(
    service,
):
    """
    Verify that carts cannot contain items from
    multiple restaurants simultaneously.

    Rejected additions must preserve the original
    restaurant association and cart contents.
    """

    service.get_or_create(
        CUSTOMER_ID,
        CUSTOMER,
    )

    original = service.add(
        CUSTOMER_ID,
        CUSTOMER,
        BURGER,
    )

    with pytest.raises(
        CartConflict,
        match="one restaurant",
    ):
        service.add(
            CUSTOMER_ID,
            CUSTOMER,
            CartItemCreate(
                restaurant_id=2,
                item_id="item-c",
            ),
        )

    assert service.repository.get(
        CUSTOMER_ID
    ) == original


# ============================================================
# Missing Cart Items
# ============================================================

@pytest.mark.parametrize(
    "operation",
    [
        "update",
        "remove",
    ],
)
def test_missing_cart_item_rejects_modification(
    service,
    operation,
):
    """
    Verify that nonexistent cart items cannot be modified.

    The cart contains a burger but does not contain fries.

    Updating or removing the missing fries must raise
    CartNotFound without modifying existing cart contents.
    """

    service.get_or_create(
        CUSTOMER_ID,
        CUSTOMER,
    )

    original = service.add(
        CUSTOMER_ID,
        CUSTOMER,
        BURGER,
    )

    with pytest.raises(
        CartNotFound,
        match="Cart item",
    ):
        if operation == "update":
            service.update_quantity(
                CUSTOMER_ID,
                CUSTOMER,
                "item-b",
                CartQuantityUpdate(quantity=1),
            )

        elif operation == "remove":
            service.remove(
                CUSTOMER_ID,
                CUSTOMER,
                "item-b",
            )

    assert service.repository.get(
        CUSTOMER_ID
    ) == original


# ============================================================
# Monetary Calculations
# ============================================================

def test_server_calculates_totals_exactly_from_catalog_prices(
    service,
    menu_data,
):
    """
    Verify accurate monetary calculations using catalog prices.

    Prices are rounded to two decimal places before
    multiplication by item quantity.

    Decimal arithmetic must preserve exact monetary totals
    rather than introduce binary floating-point errors.

    The calculated cart state must also survive persistence
    and retrieval through a separate repository instance.
    """

    menu_data[0]["price"] = 0.105
    menu_data[1]["price"] = 0.20

    service.menu_items_path.write_text(
        json.dumps(menu_data),
        encoding="utf-8",
    )

    service.get_or_create(
        CUSTOMER_ID,
        CUSTOMER,
    )

    service.add(
        CUSTOMER_ID,
        CUSTOMER,
        BURGER,
    )

    cart = service.add(
        CUSTOMER_ID,
        CUSTOMER,
        CartItemCreate(
            restaurant_id=1,
            item_id="item-b",
        ),
    )

    # ROUND_HALF_UP converts 0.105 to 0.11.
    # Two units therefore cost 0.22.
    assert cart.items[0].unit_price == Decimal("0.11")
    assert cart.items[0].total_price == Decimal("0.22")

    # The burger and fries totals should sum exactly to 0.42.
    assert (
        cart.subtotal
        == cart.total
        == Decimal("0.42")
    )

    # Retrieve the saved cart through a new repository
    # instance to verify persistent storage.
    repository = CartRepository(
        service.repository.path
    )

    assert repository.get(
        CUSTOMER_ID
    ) == cart


# ============================================================
# Invalid Catalog Prices
# ============================================================

@pytest.mark.parametrize(
    "price",
    [
        -1.0,
        "not-a-price",
        "NaN",
        "Infinity",
    ],
    ids=[
        "negative-price",
        "nonnumeric-price",
        "not-a-number",
        "infinite-price",
    ],
)
def test_add_rejects_invalid_catalog_prices(
    service,
    menu_data,
    price,
):
    """
    Verify that invalid stored prices cannot enter carts.

    Catalog data may contain malformed or otherwise invalid
    values even when normal API validation prevents clients
    from submitting them.

    Cart additions must reject negative, nonnumeric, and
    nonfinite prices without modifying the existing cart.
    """

    menu_data[0]["price"] = price

    service.menu_items_path.write_text(
        json.dumps(menu_data),
        encoding="utf-8",
    )

    original = service.get_or_create(
        CUSTOMER_ID,
        CUSTOMER,
    )

    with pytest.raises(
        CartConflict,
        match="invalid price",
    ):
        service.add(
            CUSTOMER_ID,
            CUSTOMER,
            BURGER,
        )

    assert service.repository.get(
        CUSTOMER_ID
    ) == original


# ============================================================
# Maximum Quantity Restrictions
# ============================================================

def test_add_rejects_quantity_overflow(service):
    """
    Verify that accumulated quantities cannot exceed
    the supported maximum.

    Adding an item already at its maximum permitted
    quantity must fail without modifying the cart.
    """

    service.get_or_create(
        CUSTOMER_ID,
        CUSTOMER,
    )

    cart = service.add(
        CUSTOMER_ID,
        CUSTOMER,
        BURGER.model_copy(
            update={
                "quantity": MAX_QUANTITY,
            },
        ),
    )

    with pytest.raises(
        CartConflict,
        match="maximum",
    ):
        service.add(
            CUSTOMER_ID,
            CUSTOMER,
            BURGER,
        )

    assert service.repository.get(
        CUSTOMER_ID
    ) == cart


# ============================================================
# Concurrent Cart Modifications
# ============================================================

def test_concurrent_adds_do_not_lose_items(service):
    """
    Verify that concurrent additions preserve every update.

    Eight operations add two burgers each using a thread
    pool containing four worker threads.

    Repository locking must prevent simultaneous cart
    modifications from overwriting one another.

    The final persisted cart should contain sixteen burgers
    in a single cart item.
    """

    service.get_or_create(
        CUSTOMER_ID,
        CUSTOMER,
    )

    with ThreadPoolExecutor(max_workers=4) as workers:
        list(
            workers.map(
                lambda _: service.add(
                    CUSTOMER_ID,
                    CUSTOMER,
                    BURGER,
                ),
                range(8),
            )
        )

    cart = service.repository.get(
        CUSTOMER_ID
    )

    assert len(cart.items) == 1
    assert cart.items[0].quantity == 16
    assert cart.total == Decimal("160.00")
