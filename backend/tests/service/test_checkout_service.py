
"""
Tests for the shopping cart checkout service.

These tests verify:
    - Customer eligibility and account authorization.
    - Cart ownership restrictions.
    - Rejection of missing and empty carts.
    - Validation of current menu item availability.
    - Rejection of missing menu items and restaurants.
    - Recalculation of prices using current catalog data.
    - Accurate order totals.
    - Successful order construction and persistence.
    - Historical customer and restaurant snapshots.
    - Cart clearing after successful order persistence.
    - Preservation of carts after failed checkout operations.
    - Prevention of order creation when validation fails.

The actual checkout service, cart service, and repository
implementations are used with temporary JSON storage.

Dependencies that do not directly accept storage paths
are redirected to their corresponding temporary files.

Tests invoke service functions directly without submitting
HTTP requests through FastAPI.
"""


import json
from decimal import Decimal
from uuid import UUID

import pytest

import app.services.checkout_service as checkout_service
import app.services.restaurant_service as restaurant_service

from app.repositories.order_repository import (
    create_order,
    load_orders,
)
from app.repositories.restaurant_repository import (
    load_restaurant_by_id,
)
from app.schemas.cart import (
    CartItemCreate,
)
from app.services.checkout_service import (
    CheckoutValidationError,
    checkout,
    validate_checkout,
)
from app.services.menu_service import (
    get_menu_item_for_restaurant,
)


# ============================================================
# Test Constants
# ============================================================

CUSTOMER_ID = "cust-1"

RESTAURANT_ID = 1

ITEM_ID = "item-a"

CUSTOMER = {
    "id": CUSTOMER_ID,
    "role": "customer",
    "active": True,
}


# ============================================================
# Test Fixtures
# ============================================================

@pytest.fixture
def customer(add_account):
    """
    Create an active customer account in temporary storage.

    Checkout retrieves customer information when constructing
    the historical customer snapshot.

    The returned dictionary represents the authenticated
    customer's identity.
    """

    add_account(
        CUSTOMER_ID,
        name="Alice Smith",
        role="customer",
    )

    return CUSTOMER.copy()


@pytest.fixture
def cart_service(isolated_cart_service):
    """
    Provide a cart service using isolated temporary storage.

    The shared fixture configures the actual cart repository
    and temporary restaurant and menu files.
    """

    return isolated_cart_service


@pytest.fixture
def checkout_environment(
    cart_service,
    customer,
    restaurants_file,
    menu_items_file,
    orders_file,
    monkeypatch,
):
    """
    Configure checkout dependencies to use isolated storage.

    Checkout performs operations across multiple service
    and repository modules.

    The application currently uses captured default storage
    paths in several of these modules.

    Repository and service references are therefore redirected
    explicitly to the temporary files.

    The actual menu lookup, restaurant lookup, order persistence,
    and checkout logic remain active.

    Returns:
        The isolated cart service.
    """

    def isolated_get_menu_item(
        restaurant_id,
        item_id,
    ):
        """
        Retrieve current menu item information from test storage.
        """

        return get_menu_item_for_restaurant(
            restaurant_id,
            item_id,
            restaurants_path=restaurants_file,
            menu_items_path=menu_items_file,
        )

    def isolated_load_restaurant(restaurant_id):
        """
        Retrieve restaurant information from test storage.
        """

        return load_restaurant_by_id(
            restaurant_id,
            path=restaurants_file,
        )

    def isolated_create_order(order_data):
        """
        Persist a newly created order to temporary storage.
        """

        return create_order(
            order_data,
            path=orders_file,
        )

    # Redirect checkout's menu lookup.
    monkeypatch.setattr(
        checkout_service,
        "get_menu_item_for_restaurant",
        isolated_get_menu_item,
    )

    # Redirect the restaurant repository reference used
    # by get_restaurant_by_id().
    monkeypatch.setattr(
        restaurant_service,
        "load_restaurant_by_id",
        isolated_load_restaurant,
    )

    # Use the actual order repository with an explicit
    # temporary storage path.
    monkeypatch.setattr(
        checkout_service,
        "create_order",
        isolated_create_order,
    )

    return cart_service


@pytest.fixture
def populated_cart(
    checkout_environment,
    customer,
):
    """
    Initialize a shopping cart containing two burgers.

    The actual cart service is used to create and populate
    the cart rather than inserting a manually constructed
    cart record into storage.

    Returns:
        The populated Cart model.
    """

    service = checkout_environment

    service.get_or_create(
        CUSTOMER_ID,
        customer,
    )

    return service.add(
        CUSTOMER_ID,
        customer,
        CartItemCreate(
            restaurant_id=RESTAURANT_ID,
            item_id=ITEM_ID,
            quantity=2,
        ),
    )


# ============================================================
# Checkout Authorization
# ============================================================

@pytest.mark.parametrize(
    ("user", "message"),
    [
        (
            {
                **CUSTOMER,
                "active": False,
            },
            "inactive",
        ),
        (
            {
                **CUSTOMER,
                "id": "customer-2",
            },
            "own this cart",
        ),
        (
            {
                **CUSTOMER,
                "id": "admin-1",
                "role": "admin",
            },
            "Only customers",
        ),
    ],
    ids=[
        "inactive-customer",
        "incorrect-customer",
        "incorrect-role",
    ],
)
def test_checkout_rejects_unauthorized_users(
    cart_service,
    user,
    message,
):
    """
    Verify that checkout enforces customer authorization.

    Checkout requires an active customer account whose
    identifier matches the requested shopping cart.

    Unauthorized users must be rejected before the cart
    is retrieved or validated.
    """

    with pytest.raises(
        CheckoutValidationError,
        match=message,
    ):
        validate_checkout(
            CUSTOMER_ID,
            user,
            repository=cart_service.repository,
        )


# ============================================================
# Cart Existence and Contents
# ============================================================

def test_missing_cart_rejected(
    customer,
    checkout_environment,
    orders_file,
):
    """
    Verify that checkout requires an existing shopping cart.

    No cart has been initialized for the customer.

    Checkout must fail without creating an order or
    implicitly initializing a new cart.
    """

    service = checkout_environment

    assert service.repository.get(
        CUSTOMER_ID
    ) is None

    with pytest.raises(
        CheckoutValidationError,
        match="Active cart not found",
    ):
        checkout(
            CUSTOMER_ID,
            customer,
            cart_service=service,
        )

    assert service.repository.get(
        CUSTOMER_ID
    ) is None

    assert load_orders(orders_file) == []


def test_empty_cart_rejected(
    customer,
    checkout_environment,
    orders_file,
):
    """
    Verify that an existing empty cart cannot be checked out.

    An initialized cart exists but contains no items.

    This condition must be distinguished from a missing cart.
    """

    service = checkout_environment

    original = service.get_or_create(
        CUSTOMER_ID,
        customer,
    )

    assert original.items == []

    with pytest.raises(
        CheckoutValidationError,
        match="empty cart",
    ):
        checkout(
            CUSTOMER_ID,
            customer,
            cart_service=service,
        )

    assert service.repository.get(
        CUSTOMER_ID
    ) == original

    assert load_orders(orders_file) == []


# ============================================================
# Checkout Catalog Validation
# ============================================================

def test_unavailable_item_rejected(
    customer,
    checkout_environment,
    populated_cart,
    menu_data,
    menu_items_file,
    orders_file,
):
    """
    Verify that unavailable menu items prevent checkout.

    The item is available when added to the cart but becomes
    unavailable before the customer attempts checkout.

    Checkout must revalidate current menu availability
    rather than rely on information captured when the item
    was originally added to the cart.
    """

    menu_data[0]["available"] = False

    menu_items_file.write_text(
        json.dumps(menu_data),
        encoding="utf-8",
    )

    with pytest.raises(
        CheckoutValidationError,
        match="unavailable",
    ):
        checkout(
            CUSTOMER_ID,
            customer,
            cart_service=checkout_environment,
        )

    assert checkout_environment.repository.get(
        CUSTOMER_ID
    ) == populated_cart

    assert load_orders(orders_file) == []


def test_missing_menu_item_rejected(
    customer,
    checkout_environment,
    populated_cart,
    menu_data,
    menu_items_file,
    orders_file,
):
    """
    Verify that removed menu items prevent checkout.

    The burger is removed from the current restaurant menu
    after being added to the customer's shopping cart.

    Checkout must reject the missing item and preserve the
    original cart for subsequent correction.
    """

    remaining_items = [
        item
        for item in menu_data
        if item["id"] != ITEM_ID
    ]

    menu_items_file.write_text(
        json.dumps(remaining_items),
        encoding="utf-8",
    )

    with pytest.raises(
        CheckoutValidationError,
        match="Menu item not found",
    ):
        checkout(
            CUSTOMER_ID,
            customer,
            cart_service=checkout_environment,
        )

    assert checkout_environment.repository.get(
        CUSTOMER_ID
    ) == populated_cart

    assert load_orders(orders_file) == []


def test_missing_restaurant_rejected(
    customer,
    checkout_environment,
    populated_cart,
    restaurant_data,
    restaurants_file,
    orders_file,
):
    """
    Verify that removed restaurants prevent checkout.

    The restaurant associated with the shopping cart is
    removed from current restaurant storage.

    Checkout must reject the missing restaurant before
    constructing or persisting an order.
    """

    remaining_restaurants = [
        restaurant
        for restaurant in restaurant_data
        if restaurant["id"] != RESTAURANT_ID
    ]

    restaurants_file.write_text(
        json.dumps(remaining_restaurants),
        encoding="utf-8",
    )

    with pytest.raises(
        CheckoutValidationError,
        match="Restaurant not found",
    ):
        checkout(
            CUSTOMER_ID,
            customer,
            cart_service=checkout_environment,
        )

    assert checkout_environment.repository.get(
        CUSTOMER_ID
    ) == populated_cart

    assert load_orders(orders_file) == []


# ============================================================
# Checkout Price Recalculation
# ============================================================

def test_checkout_recalculates_current_catalog_prices(
    customer,
    checkout_environment,
    populated_cart,
    menu_data,
    menu_items_file,
):
    """
    Verify that checkout uses current catalog information.

    A burger initially costing 10.00 is added to the cart.

    Its catalog price and descriptive properties are changed
    before checkout validation.

    Checkout must use the current information rather than
    preserve outdated values from the shopping cart.
    """

    assert populated_cart.items[0].unit_price == Decimal("10.00")

    menu_data[0].update({
        "name": "Updated Burger",
        "description": "Updated description",
        "price": 12.50,
    })

    menu_items_file.write_text(
        json.dumps(menu_data),
        encoding="utf-8",
    )

    validated = validate_checkout(
        CUSTOMER_ID,
        customer,
        repository=checkout_environment.repository,
    )

    assert validated["items"] == [
        {
            "item_id": ITEM_ID,
            "name": "Updated Burger",
            "description": "Updated description",
            "quantity": 2,
            "unit_price": 12.50,
            "total_price": 25.00,
        },
    ]

    assert validated["subtotal"] == 25.00
    assert validated["total"] == 25.00

    # Validation alone must not modify the stored cart.
    assert checkout_environment.repository.get(
        CUSTOMER_ID
    ) == populated_cart


def test_checkout_calculates_totals_using_decimal_rounding(
    customer,
    checkout_environment,
    populated_cart,
    menu_data,
    menu_items_file,
):
    """
    Verify that checkout uses decimal monetary calculations.

    Prices must be rounded to two decimal places before
    multiplication by item quantities.

    The validated subtotal should equal the sum of the
    individually calculated line totals.
    """

    service = checkout_environment

    service.add(
        CUSTOMER_ID,
        customer,
        CartItemCreate(
            restaurant_id=RESTAURANT_ID,
            item_id="item-b",
            quantity=1,
        ),
    )

    menu_data[0]["price"] = 0.105
    menu_data[1]["price"] = 0.20

    menu_items_file.write_text(
        json.dumps(menu_data),
        encoding="utf-8",
    )

    validated = validate_checkout(
        CUSTOMER_ID,
        customer,
        repository=service.repository,
    )

    burger, fries = validated["items"]

    assert burger["unit_price"] == 0.11
    assert burger["total_price"] == 0.22

    assert fries["unit_price"] == 0.20
    assert fries["total_price"] == 0.20

    assert validated["subtotal"] == 0.42
    assert validated["total"] == 0.42


# ============================================================
# Successful Checkout and Order Persistence
# ============================================================

def test_successful_checkout_creates_order_and_clears_cart(
    customer,
    checkout_environment,
    populated_cart,
    orders_file,
):
    """
    Verify that successful checkout creates and saves an order.

    Checkout should return an Order containing the expected
    customer, restaurant, purchased items, calculated prices,
    and initial order status.

    The order must be persisted to storage.

    Once persistence succeeds, the customer's cart should
    return to its original empty state.
    """

    service = checkout_environment

    order = checkout(
        CUSTOMER_ID,
        customer,
        cart_service=service,
    )

    # Verify the generated order and its associations.
    assert UUID(order.id).version == 4

    assert order.customer_id == CUSTOMER_ID
    assert order.restaurant_id == RESTAURANT_ID
    assert order.status == "placed"

    # Verify purchased item information and totals.
    assert len(order.items) == 1

    assert order.items[0].name == "Burger"
    assert order.items[0].quantity == 2
    assert order.items[0].unit_price == 10.00
    assert order.items[0].total_price == 20.00

    assert order.subtotal == 20.00
    assert order.total == 20.00

    # Verify actual order persistence through the repository.
    assert load_orders(orders_file) == [
        order.model_dump(mode="json")
    ]

    # Checkout should clear the existing cart rather than
    # permanently delete it.
    remaining = service.repository.get(
        CUSTOMER_ID
    )

    assert remaining is not None
    assert remaining.id == populated_cart.id
    assert remaining.customer_id == CUSTOMER_ID
    assert remaining.restaurant_id is None
    assert remaining.items == []
    assert remaining.total == Decimal("0.00")


# ============================================================
# Historical Order Snapshots
# ============================================================

def test_order_captures_customer_and_restaurant_snapshots(
    customer,
    checkout_environment,
    populated_cart,
    customers_file,
    orders_file,
):
    """
    Verify that orders retain historical account information.

    Customer and restaurant names and addresses must be
    captured when checkout creates an order.

    Persisted snapshots allow historical orders to retain
    their original information even when account or
    restaurant details subsequently change.
    """

    customers = json.loads(
        customers_file.read_text(
            encoding="utf-8"
        )
    )

    customers[0]["address"] = "123 Main St"

    customers_file.write_text(
        json.dumps(customers),
        encoding="utf-8",
    )

    order = checkout(
        CUSTOMER_ID,
        customer,
        cart_service=checkout_environment,
    )

    assert order.customer_snapshot.name == "Alice Smith"

    assert (
        order.customer_snapshot.address
        == "123 Main St"
    )

    assert (
        order.restaurant_snapshot.name
        == "Restaurant One"
    )

    assert (
        order.restaurant_snapshot.address
        == "123 Main Street"
    )

    assert order.items[0].name == "Burger"

    saved = load_orders(
        orders_file
    )[0]

    assert saved["customer_snapshot"] == {
        "name": "Alice Smith",
        "address": "123 Main St",
    }

    assert saved["restaurant_snapshot"] == {
        "name": "Restaurant One",
        "address": "123 Main Street",
    }


# ============================================================
# Failed Order Persistence
# ============================================================

def test_failed_order_persistence_does_not_clear_cart(
    customer,
    checkout_environment,
    populated_cart,
    orders_file,
    monkeypatch,
):
    """
    Verify that failed order persistence preserves the cart.

    Order creation may fail even after the customer, cart,
    restaurant, and menu items have been validated.

    Checkout must translate the persistence failure into
    CheckoutValidationError and must not clear the
    customer's cart.
    """

    def fail_to_save(order_data):
        """
        Simulate a repository failure before an order is saved.
        """

        raise OSError(
            "Simulated storage failure"
        )

    monkeypatch.setattr(
        checkout_service,
        "create_order",
        fail_to_save,
    )

    with pytest.raises(
        CheckoutValidationError,
        match="Failed to save order",
    ):
        checkout(
            CUSTOMER_ID,
            customer,
            cart_service=checkout_environment,
        )

    assert checkout_environment.repository.get(
        CUSTOMER_ID
    ) == populated_cart

    assert load_orders(orders_file) == []


# ============================================================
# Checkout Operation Ordering
# ============================================================

def test_order_is_saved_before_cart_is_cleared(
    customer,
    checkout_environment,
    populated_cart,
    orders_file,
    monkeypatch,
):
    """
    Verify that order persistence precedes cart clearing.

    Clearing the cart before saving the order could cause
    the customer's selected items to be lost if order
    persistence subsequently fails.

    The cart clearing operation is monitored to confirm
    that the order already exists in storage.
    """

    service = checkout_environment

    original_clear = service.clear

    def monitored_clear(customer_id, user):
        """
        Confirm that an order exists before clearing the cart.
        """

        saved_orders = load_orders(
            orders_file
        )

        assert len(saved_orders) == 1

        assert (
            saved_orders[0]["customer_id"]
            == CUSTOMER_ID
        )

        return original_clear(
            customer_id,
            user,
        )

    monkeypatch.setattr(
        service,
        "clear",
        monitored_clear,
    )

    order = checkout(
        CUSTOMER_ID,
        customer,
        cart_service=service,
    )

    assert load_orders(
        orders_file
    )[0]["id"] == order.id

    remaining = service.repository.get(
        CUSTOMER_ID
    )

    assert remaining.items == []
