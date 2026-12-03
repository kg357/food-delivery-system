
"""
Business logic for shopping cart checkout and order creation.

The checkout service is responsible for:
    - Authorizing customers to complete checkout.
    - Validating active shopping carts.
    - Rechecking menu item availability.
    - Recalculating prices using current menu information.
    - Constructing and persisting customer orders.
    - Capturing customer and restaurant information snapshots.
    - Clearing shopping carts after successful order persistence.

Checkout does not rely exclusively on prices or availability
information previously recorded in the shopping cart.

Menu item information is retrieved again before an order
is created to account for changes made after items were
originally added to the cart.

Monetary calculations use Decimal arithmetic before conversion
to the monetary representation expected by the order schema.
"""


from decimal import ROUND_HALF_UP, Decimal

from app.api.dependencies import CUSTOMER
from app.core.identifiers import generate_order_id
from app.repositories.cart_repository import CartRepository
from app.repositories.order_repository import create_order
from app.schemas.order import Order
from app.services.cart_service import CartService
from app.services.customer_service import get_customer
from app.services.menu_service import get_menu_item_for_restaurant
from app.services.restaurant_service import get_restaurant_by_id


# ============================================================
# Checkout Service Exceptions
# ============================================================

class CheckoutValidationError(ValueError):
    """
    Indicate that a checkout operation cannot be completed.

    Checkout errors may result from unauthorized access,
    invalid cart contents, unavailable menu items, or failures
    encountered while persisting an order.
    """

    pass


# ============================================================
# Checkout Validation
# ============================================================

def validate_checkout(
    customer_id: str,
    user: dict,
    repository: CartRepository | None = None,
) -> dict:
    """
    Validate a shopping cart and prepare its order information.

    Args:
        customer_id: Unique identifier of the customer.
        user: Authenticated user's account information.
        repository: Optional alternative cart repository.

    Returns:
        A dictionary containing the validated customer and
        restaurant identifiers, order items, subtotal, and total.

    Raises:
        CheckoutValidationError: If the customer is unauthorized,
            the cart is invalid, or a requested menu item cannot
            be purchased.

    Current menu item information is used to recalculate prices
    and confirm availability before an order is constructed.

    This function prepares order information without persisting
    an order or modifying the shopping cart.
    """

    if repository is None:
        repository = CartRepository()

    # ========================================================
    # Customer Authorization
    # ========================================================

    if user["role"] != CUSTOMER:
        raise CheckoutValidationError(
            "Only customers may checkout"
        )

    if not user["active"]:
        raise CheckoutValidationError(
            "Customer account is inactive"
        )

    # Customers may only complete checkout using their own carts.
    if user["id"] != customer_id:
        raise CheckoutValidationError(
            "You do not own this cart"
        )

    # ========================================================
    # Shopping Cart Validation
    # ========================================================

    cart = repository.get(customer_id)

    if cart is None:
        raise CheckoutValidationError("Active cart not found")

    if not cart.items:
        raise CheckoutValidationError(
            "Cannot checkout an empty cart"
        )

    if cart.restaurant_id is None:
        raise CheckoutValidationError(
            "Cart is missing a restaurant"
        )

    # ========================================================
    # Menu Item Validation and Price Calculation
    # ========================================================

    validated_items = []
    subtotal = Decimal("0.00")

    for cart_item in cart.items:

        # Retrieve current menu information because an item's
        # price or availability may have changed since it was
        # originally added to the shopping cart.
        try:
            menu_item = get_menu_item_for_restaurant(
                cart.restaurant_id,
                cart_item.item_id,
            )

        except ValueError as error:
            raise CheckoutValidationError(str(error)) from error

        if not menu_item["available"]:
            raise CheckoutValidationError(
                f"{menu_item['name']} is unavailable"
            )

        # Convert the current menu price through its string
        # representation before rounding to two decimal places.
        current_price = Decimal(
            str(menu_item["price"])
        ).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

        line_total = current_price * cart_item.quantity
        subtotal += line_total

        # Capture current menu item information so the order
        # retains the purchased item's details and prices.
        #
        # Monetary values are converted to float to match
        # the existing order schema.
        validated_items.append(
            {
                "item_id": menu_item["id"],
                "name": menu_item["name"],
                "description": menu_item["description"],
                "quantity": cart_item.quantity,
                "unit_price": float(current_price),
                "total_price": float(line_total),
            }
        )

    # ========================================================
    # Validated Order Information
    # ========================================================

    # No additional taxes, delivery fees, or discounts are
    # applied by the current checkout implementation.
    total = subtotal

    return {
        "customer_id": customer_id,
        "restaurant_id": cart.restaurant_id,
        "items": validated_items,
        "subtotal": float(subtotal),
        "total": float(total),
    }


# ============================================================
# Order Creation and Checkout Completion
# ============================================================

def checkout(
    customer_id: str,
    user: dict,
    cart_service: CartService | None = None,
) -> Order:
    """
    Complete checkout and persist a new customer order.

    Args:
        customer_id: Unique identifier of the customer.
        user: Authenticated user's account information.
        cart_service: Optional alternative cart service.

    Returns:
        An Order model representing the newly created order.

    Raises:
        CheckoutValidationError: If checkout validation fails
            or an error occurs while persisting the order.

    The checkout process validates the cart, constructs an
    order record, persists the order, and clears the shopping
    cart after the order has been successfully saved.
    """

    if cart_service is None:
        cart_service = CartService(CartRepository())

    # Validate the cart using the same repository associated
    # with the supplied cart service.
    validated = validate_checkout(
        customer_id,
        user,
        repository=cart_service.repository,
    )

    # ========================================================
    # Customer and Restaurant Information
    # ========================================================

    customer = get_customer(customer_id, user)

    restaurant = get_restaurant_by_id(
        validated["restaurant_id"]
    )

    # ========================================================
    # Order Construction
    # ========================================================

    order_data = {
        "id": generate_order_id(),
        "customer_id": validated["customer_id"],
        "restaurant_id": validated["restaurant_id"],
        "items": validated["items"],
        "subtotal": validated["subtotal"],
        "total": validated["total"],

        # Newly created orders begin with the placed status.
        "status": "placed",

        # Preserve customer information at the time of checkout.
        "customer_snapshot": {
            "name": customer.name,
            "address": customer.address,
        },

        # Preserve restaurant information at the time of checkout.
        "restaurant_snapshot": {
            "name": restaurant.name,
            "address": restaurant.address,
        },
    }

    # ========================================================
    # Order Persistence
    # ========================================================

    try:
        create_order(order_data)

    except Exception as error:
        raise CheckoutValidationError(
            f"Failed to save order: {error}"
        ) from error

    # ========================================================
    # Cart Clearing and Order Response
    # ========================================================

    # Clear the shopping cart only after the order has been
    # successfully persisted. A failed order save therefore
    # does not remove the customer's cart contents.
    cart_service.clear(customer_id, user)

    return Order(**order_data)
