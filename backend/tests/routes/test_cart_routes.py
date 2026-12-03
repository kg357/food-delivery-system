
"""
Tests for the shopping cart API routes.

These tests verify:
    - Shopping cart initialization and retrieval.
    - Cart item addition and quantity updates.
    - Cart item removal and cart clearing.
    - Calculation and serialization of monetary values.
    - Prevention of unauthorized cart access.
    - Rejection of invalid item quantities.
    - Handling nonexistent carts and menu items.
    - Rejection of client-supplied prices.
    - Enforcement of single-restaurant cart restrictions.

The actual cart service and repository implementations
are used with isolated temporary JSON storage.

Authentication is overridden to simulate different users
and account states independently of token validation.

Pytest restores dependency overrides and patched functions
after each test.
"""


import pytest

from app.api.routes.cart import get_cart_service
from app.main import app


# ============================================================
# Test Constants
# ============================================================

# Base endpoint for the simulated customer's shopping cart.
URL = "/customers/alice/cart"

# Valid menu item addition request using the shared menu data.
ITEM = {
    "restaurant_id": 1,
    "item_id": "item-a",
    "quantity": 2,
}


# ============================================================
# Test Fixtures
# ============================================================


@pytest.fixture
def cart_api(
    api_client,
    override_user,
    isolated_cart_service,
    monkeypatch,
):
    """
    Provide a client using simulated authentication and
    isolated shopping cart storage.

    Returns:
        A tuple containing:
            client: Configured FastAPI test client.
            user: Mutable simulated authentication context.

    Shared fixtures provide account simulation and isolated
    service construction.

    The cart service dependency is overridden locally because
    this configuration is specific to cart route testing.
    """

    user = override_user(
        user_id="alice",
        role="customer",
        active=True,
    )

    monkeypatch.setitem(
        app.dependency_overrides,
        get_cart_service,
        lambda: isolated_cart_service,
    )

    return api_client, user



# ============================================================
# Shopping Cart Lifecycle
# ============================================================

def test_cart_api_lifecycle(cart_api):
    """
    Verify the complete shopping cart lifecycle.

    This test performs successive cart operations using
    the same customer and persistent cart repository.

    It verifies that cart contents, quantities, calculated
    prices, and identifiers remain consistent throughout
    initialization, modification, removal, and clearing.
    """

    client, _ = cart_api

    # --------------------------------------------------------
    # Cart Initialization
    # --------------------------------------------------------

    empty = client.get(URL)

    assert empty.status_code == 200
    assert empty.headers["Cache-Control"] == "no-store"
    assert empty.json()["customer_id"] == "alice"
    assert empty.json()["subtotal"] == "0.00"

    # Repeated retrieval must return the same cart rather
    # than initialize another cart for the customer.
    assert client.get(URL).json() == empty.json()

    # --------------------------------------------------------
    # Cart Item Addition
    # --------------------------------------------------------

    added = client.post(
        f"{URL}/items",
        json=ITEM,
    )

    assert added.status_code == 200

    # Verify item information, quantity, and calculated
    # monetary values returned by the cart schema.
    assert added.json()["items"] == [
        {
            "item_id": "item-a",
            "name": "Burger",
            "quantity": 2,
            "unit_price": "10.00",
            "total_price": "20.00",
        }
    ]

    assert added.json()["total"] == "20.00"

    # Retrieve the cart again to verify that the addition
    # was persisted rather than only returned in the response.
    assert client.get(URL).json() == added.json()

    # --------------------------------------------------------
    # Cart Item Quantity Update
    # --------------------------------------------------------

    changed = client.patch(
        f"{URL}/items/item-a",
        json={"quantity": 3},
    )

    assert changed.status_code == 200
    assert changed.json()["subtotal"] == "30.00"

    # --------------------------------------------------------
    # Individual Cart Item Removal
    # --------------------------------------------------------

    # Removing the final item should restore the original
    # empty cart state without changing its identifier.
    assert client.delete(
        f"{URL}/items/item-a"
    ).json() == empty.json()

    # --------------------------------------------------------
    # Cart Clearing
    # --------------------------------------------------------

    client.post(
        f"{URL}/items",
        json=ITEM,
    )

    assert client.delete(
        f"{URL}/items"
    ).json() == empty.json()

    # Repeated clearing should preserve the empty cart state.
    assert client.delete(
        f"{URL}/items"
    ).json() == empty.json()


# ============================================================
# Shopping Cart Authorization
# ============================================================

@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("GET", "", None),
        ("POST", "/items", ITEM),
        ("PATCH", "/items/item-a", {"quantity": 1}),
        ("DELETE", "/items/item-a", None),
        ("DELETE", "/items", None),
    ],
)
@pytest.mark.parametrize(
    "identity",
    [
        {"id": "bob"},
        {"active": False},
        {"role": "admin"},
    ],
)
def test_cart_endpoints_reject_other_inactive_or_wrong_role_users(
    cart_api,
    method,
    suffix,
    body,
    identity,
):
    """
    Verify that cart operations enforce authorization rules.

    Every cart endpoint is tested against three unauthorized
    authentication contexts:
        - A different customer.
        - An inactive customer.
        - A user without the customer role.

    The two parametrization decorators produce fifteen
    independent test cases.

    Unauthorized requests must return HTTP 403 without
    modifying the customer's existing shopping cart.
    """

    client, user = cart_api

    # Establish an existing cart before testing unauthorized
    # retrieval and modification attempts.
    client.get(URL)

    original = client.post(
        f"{URL}/items",
        json=ITEM,
    ).json()

    # Preserve the original authentication context before
    # simulating an unauthorized user.
    owner = user.copy()
    user.update(identity)

    assert client.request(
        method,
        URL + suffix,
        json=body,
    ).status_code == 403

    # Restore the authorized user and verify that the
    # rejected request did not alter persistent cart contents.
    user.update(owner)

    assert client.get(URL).json() == original


# ============================================================
# Cart Item Quantity Validation
# ============================================================

@pytest.mark.parametrize(
    "quantity",
    [
        0,
        -1,
        1.5,
        "2",
        True,
        None,
        2_147_483_648,
    ],
)
def test_cart_api_rejects_invalid_quantities(
    cart_api,
    quantity,
):
    """
    Verify that invalid quantities are rejected.

    Both item addition and quantity update endpoints are
    tested against:
        - Zero and negative quantities.
        - Non-integer numeric values.
        - Numeric strings.
        - Boolean values.
        - Null values.
        - Quantities exceeding the supported maximum.

    Invalid requests must return HTTP 422 without changing
    existing shopping cart contents.
    """

    client, _ = cart_api

    client.get(URL)

    original = client.post(
        f"{URL}/items",
        json=ITEM,
    ).json()

    # Validate quantities supplied during item addition.
    assert client.post(
        f"{URL}/items",
        json={
            **ITEM,
            "quantity": quantity,
        },
    ).status_code == 422

    # Validate quantities supplied during item updates.
    assert client.patch(
        f"{URL}/items/item-a",
        json={"quantity": quantity},
    ).status_code == 422

    # Rejected modifications must preserve the original cart.
    assert client.get(URL).json() == original


# ============================================================
# Missing Shopping Carts
# ============================================================

def test_add_item_without_active_cart_returns_404(cart_api):
    """
    Verify that adding an item requires an existing cart.

    The cart modification endpoint should not implicitly
    initialize a shopping cart when no active cart exists.
    """

    client, _ = cart_api

    assert client.post(
        f"{URL}/items",
        json=ITEM,
    ).status_code == 404


# ============================================================
# Missing Cart and Menu Items
# ============================================================

def test_remove_missing_cart_item_returns_404(cart_api):
    """
    Verify that removing a nonexistent cart item returns 404.
    """

    client, _ = cart_api

    client.get(URL)

    assert client.delete(
        f"{URL}/items/missing"
    ).status_code == 404


def test_update_missing_cart_item_returns_404(cart_api):
    """
    Verify that updating a nonexistent cart item returns 404.
    """

    client, _ = cart_api

    client.get(URL)

    assert client.patch(
        f"{URL}/items/missing",
        json={"quantity": 1},
    ).status_code == 404


def test_add_missing_menu_item_returns_404(cart_api):
    """
    Verify that nonexistent menu items cannot be added.

    The cart exists, but the requested menu item identifier
    does not correspond to an item in the restaurant's menu.
    """

    client, _ = cart_api

    client.get(URL)

    assert client.post(
        f"{URL}/items",
        json={
            **ITEM,
            "item_id": "missing",
        },
    ).status_code == 404


# ============================================================
# Protected Cart Item Properties
# ============================================================

def test_add_item_rejects_client_supplied_price(cart_api):
    """
    Verify that clients cannot assign menu item prices.

    Item prices must originate from persistent menu data
    rather than values supplied in cart modification requests.

    The request schema should reject the unsupported
    unit_price property with HTTP 422.
    """

    client, _ = cart_api

    client.get(URL)

    assert client.post(
        f"{URL}/items",
        json={
            **ITEM,
            "unit_price": 0,
        },
    ).status_code == 422


# ============================================================
# Restaurant Consistency
# ============================================================

def test_cart_rejects_items_from_another_restaurant(cart_api):
    """
    Verify that a cart cannot contain items from multiple restaurants.

    The cart initially contains an item from Restaurant 1.

    Attempting to add an item associated with Restaurant 2
    must produce HTTP 409 because the request conflicts
    with the single-restaurant cart restriction.
    """

    client, _ = cart_api

    client.get(URL)

    client.post(
        f"{URL}/items",
        json=ITEM,
    )

    assert client.post(
        f"{URL}/items",
        json={
            "restaurant_id": 2,
            "item_id": "item-c",
        },
    ).status_code == 409
