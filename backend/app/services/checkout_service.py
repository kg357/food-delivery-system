from decimal import ROUND_HALF_UP, Decimal

from app.api.dependencies import CUSTOMER
from app.core.identifiers import generate_order_id
from app.repositories.cart_repository import (
    CartRepository,
)
from app.repositories.order_repository import create_order
from app.schemas.order import Order
from app.services.cart_service import CartService
from app.services.menu_service import (
    get_menu_item_for_restaurant,
)
from app.services.customer_service import get_customer
from app.services.restaurant_service import get_restaurant_by_id


class CheckoutValidationError(
    ValueError
):
    pass


def validate_checkout(
    customer_id: str,
    user: dict,
    repository: CartRepository | None = None
) -> dict:
    """
    Validate the customer and cart, re-check menu items,
    and recalculate prices from current menu data.
    """
    if repository is None:
        repository = CartRepository()

    if user["role"] != CUSTOMER:
        raise CheckoutValidationError("Only customers may checkout")

    if not user["active"]: 
        raise CheckoutValidationError("Customer account is inactive")

    if user["id"] != customer_id:
        raise CheckoutValidationError("You do not own this cart")

    cart = repository.get(customer_id)
    if cart is None:
        raise CheckoutValidationError("Active cart not found")

    if not cart.items:
        raise CheckoutValidationError("Cannot checkout an empty cart")

    if cart.restaurant_id is None:
        raise CheckoutValidationError("Cart is missing a restaurant")


    validated_items = []
    subtotal = Decimal("0.00")

    for cart_item in cart.items:
        try:
            menu_item = get_menu_item_for_restaurant(cart.restaurant_id, cart_item.item_id)

        except ValueError as error:
            raise CheckoutValidationError(str(error)) from error

        if not menu_item["available"]:
            raise CheckoutValidationError(f"{menu_item['name']} is unavailable")

        current_price = Decimal(str(menu_item["price"])).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )

        line_total = current_price * cart_item.quantity
        subtotal += line_total

        validated_items.append({
            "item_id": menu_item["id"],
            "name": menu_item["name"],
            "description": menu_item["description"],
            "quantity": cart_item.quantity,
            "unit_price": float(current_price),
            "total_price": float(line_total),
            }
        )

    total = subtotal

    return {
        "customer_id": customer_id,
        "restaurant_id": cart.restaurant_id,
        "items": validated_items,
        "subtotal": float(subtotal),
        "total": float(total),
    }


def checkout(
    customer_id: str,
    user: dict,
    cart_service: CartService | None = None,
) -> Order:
    """
    Validate the cart, create and persist an order,
    then clear the cart only after success.
    """
    if cart_service is None:
        cart_service = CartService(CartRepository())

    validated = validate_checkout(customer_id, user, repository=cart_service.repository)

    customer = get_customer(customer_id, user)
    restaurant = get_restaurant_by_id(validated["restaurant_id"])

    order_data = {
        "id": generate_order_id(),
        "customer_id": validated["customer_id"],
        "restaurant_id": validated["restaurant_id"],
        "items": validated["items"],
        "subtotal": validated["subtotal"],
        "total": validated["total"],
        "status": "placed", #initial status for later epics
        "customer_snapshot": {
            "name": customer.name,
            "address": customer.address,
        },
        "restaurant_snapshot": {
            "name": restaurant.name,
            "address": restaurant.address,
        },
    }

    try:
        create_order(order_data)
    except Exception as error:
        raise CheckoutValidationError(
            f"Failed to save order: {error}"
        ) from error
    
    cart_service.clear(customer_id, user)

    return Order(**order_data)