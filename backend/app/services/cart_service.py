
"""
Business logic for shopping cart management.

The cart service is responsible for:
    - Authorizing access to customer shopping carts.
    - Retrieving and initializing active carts.
    - Adding menu items to carts.
    - Updating existing item quantities.
    - Removing individual cart items.
    - Clearing cart contents.
    - Validating menu item availability and prices.

A shopping cart may contain items from only one restaurant
at a time. Adding an existing menu item increases its
quantity rather than creating a duplicate cart entry.

Monetary values are represented using Decimal and rounded
to two decimal places.

Persistent storage and concurrency protection are delegated
to the cart repository.
"""


from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

from app.core.config import MENU_ITEMS_FILE, RESTAURANTS_FILE
from app.core.identifiers import generate_cart_id
from app.repositories.cart_repository import CartRepository
from app.schemas.cart import (
    MAX_QUANTITY,
    Cart,
    CartItem,
    CartItemCreate,
    CartQuantityUpdate,
)
from app.services.menu_service import get_menu_item_for_restaurant


# ============================================================
# Cart Service Exceptions
# ============================================================

class CartError(ValueError):
    """
    Base exception for shopping cart business logic errors.

    Specialized exceptions allow the API layer to distinguish
    between different categories of cart operation failures.
    """

    pass


class CartNotFound(CartError):
    """
    Indicate that a requested cart or menu item does not exist.
    """

    pass


class CartConflict(CartError):
    """
    Indicate that an operation conflicts with cart business rules.

    Examples include adding items from another restaurant,
    exceeding quantity restrictions, and adding unavailable items.
    """

    pass


class CartForbidden(CartError):
    """
    Indicate that a user is not authorized to access a cart.
    """

    pass


# ============================================================
# Cart Service
# ============================================================

class CartService:
    """
    Manage shopping cart operations and enforce cart business rules.

    The service validates customer access, retrieves current
    menu item information, and delegates persistent cart
    modifications to the repository.

    Repository and storage path dependencies may be supplied
    independently to support isolated testing.
    """

    # ============================================================
    # Service Initialization
    # ============================================================

    def __init__(
        self,
        repository: CartRepository,
        restaurants_path: Path = RESTAURANTS_FILE,
        menu_items_path: Path = MENU_ITEMS_FILE,
    ):
        """
        Initialize the cart service and its dependencies.

        Args:
            repository: Repository responsible for cart persistence.
            restaurants_path: Location of restaurant JSON storage.
            menu_items_path: Location of menu item JSON storage.
        """

        self.repository = repository
        self.restaurants_path = restaurants_path
        self.menu_items_path = menu_items_path


    # ============================================================
    # Customer Authorization
    # ============================================================

    @staticmethod
    def _check_customer(customer_id: str, user: dict) -> None:
        """
        Verify that the authenticated user may access a cart.

        Args:
            customer_id: Identifier of the customer owning the cart.
            user: Authenticated user's account information.

        Raises:
            CartForbidden: If the user does not own the cart,
                does not have the customer role, or is inactive.

        Cart access is restricted to active customers operating
        on their own shopping carts.
        """

        if user["id"] != customer_id or user["role"] != "customer":
            raise CartForbidden(
                "Only the customer can access their cart"
            )

        if not user["active"]:
            raise CartForbidden("Customer account is inactive")


    # ============================================================
    # Cart Retrieval and Initialization
    # ============================================================

    def get_or_create(self, customer_id: str, user: dict) -> Cart:
        """
        Retrieve a customer's active cart or initialize a new one.

        Args:
            customer_id: Unique identifier of the customer.
            user: Authenticated user's account information.

        Returns:
            The existing cart if one is stored, otherwise
            a newly initialized cart.

        Raises:
            CartForbidden: If the user cannot access the cart.
        """

        self._check_customer(customer_id, user)

        # Use the repository's protected modification operation
        # so concurrent requests do not independently create carts.
        return self.repository.change(
            customer_id,
            lambda cart: cart or Cart(
                id=generate_cart_id(),
                customer_id=customer_id,
            ),
        )


    # ============================================================
    # Shared Cart Modification Logic
    # ============================================================

    def _modify(
        self,
        customer_id: str,
        user: dict,
        action: Callable[[Cart], None],
    ) -> Cart:
        """
        Apply a modification to an existing shopping cart.

        Args:
            customer_id: Unique identifier of the customer.
            user: Authenticated user's account information.
            action: Callable that modifies the existing Cart model.

        Returns:
            The updated Cart model.

        Raises:
            CartForbidden: If the user cannot access the cart.
            CartNotFound: If no active cart exists.

        This helper centralizes authorization and cart existence
        checks for operations that modify existing carts.
        """

        self._check_customer(customer_id, user)

        def update(cart: Cart | None) -> Cart:
            """
            Apply the supplied action to an existing cart.

            A missing cart is rejected rather than automatically
            initialized during a modification operation.
            """

            if cart is None:
                raise CartNotFound("Active cart not found")

            action(cart)

            return cart

        # The repository protects the complete read-modify-write
        # operation using its associated file lock.
        return self.repository.change(customer_id, update)


    # ============================================================
    # Adding Cart Items
    # ============================================================

    def add(
        self,
        customer_id: str,
        user: dict,
        request: CartItemCreate,
    ) -> Cart:
        """
        Add a menu item to an existing shopping cart.

        Args:
            customer_id: Unique identifier of the customer.
            user: Authenticated user's account information.
            request: Validated menu item addition request.

        Returns:
            The updated shopping cart.

        Raises:
            CartForbidden: If the user cannot access the cart.
            CartNotFound: If the cart, restaurant, or requested
                menu item does not exist.
            CartConflict: If the requested operation violates
                cart restrictions.

        Adding an existing menu item increases its quantity
        and refreshes its stored name and unit price using
        current menu information.
        """

        def add_item(cart: Cart) -> None:
            """
            Validate and insert a menu item into the cart.

            All cart items must belong to the same restaurant.
            Existing entries are replaced with an updated item
            containing the combined quantity.
            """

            # Prevent items from different restaurants from
            # being combined within a single shopping cart.
            if (
                cart.restaurant_id is not None
                and cart.restaurant_id != request.restaurant_id
            ):
                raise CartConflict(
                    "Cart items must belong to one restaurant"
                )

            # Retrieve current menu information rather than
            # accepting item names or prices from the client.
            try:
                menu_item = get_menu_item_for_restaurant(
                    request.restaurant_id,
                    request.item_id,
                    self.restaurants_path,
                    self.menu_items_path,
                )

            except ValueError as error:
                raise CartNotFound(str(error)) from error

            if not menu_item["available"]:
                raise CartConflict("Menu item is unavailable")

            # Validate the current menu price and convert it
            # to a Decimal monetary value.
            try:
                unit_price = Decimal(str(menu_item["price"]))

                if not unit_price.is_finite() or unit_price < 0:
                    raise InvalidOperation

                unit_price = unit_price.quantize(
                    Decimal("0.01"),
                    rounding=ROUND_HALF_UP,
                )

            except InvalidOperation as error:
                raise CartConflict(
                    "Menu item has an invalid price"
                ) from error

            quantity = request.quantity

            # Combine quantities when the requested menu item
            # is already present in the shopping cart.
            for index, item in enumerate(cart.items):
                if item.item_id == request.item_id:
                    quantity += item.quantity

                    if quantity > MAX_QUANTITY:
                        raise CartConflict(
                            "Cart item quantity exceeds the maximum"
                        )

                    break

            else:
                # No existing item was found, so the new item
                # will be inserted at the end of the collection.
                index = len(cart.items)

            # Replace an existing entry or append a new entry
            # while preserving the order of other cart items.
            cart.items[index:index + 1] = [
                CartItem(
                    item_id=request.item_id,
                    name=menu_item["name"],
                    unit_price=unit_price,
                    quantity=quantity,
                )
            ]

            # Associate the cart with the item's restaurant.
            cart.restaurant_id = request.restaurant_id

        return self._modify(customer_id, user, add_item)


    # ============================================================
    # Cart Item Quantity Updates
    # ============================================================

    def update_quantity(
        self,
        customer_id: str,
        user: dict,
        item_id: str,
        request: CartQuantityUpdate,
    ) -> Cart:
        """
        Replace the quantity of an existing cart item.

        Args:
            customer_id: Unique identifier of the customer.
            user: Authenticated user's account information.
            item_id: Identifier of the cart item to update.
            request: Validated quantity update request.

        Returns:
            The updated shopping cart.

        Raises:
            CartForbidden: If the user cannot access the cart.
            CartNotFound: If the cart or requested item is missing.

        The new quantity replaces the previous quantity rather
        than being added to it.
        """

        def update_item(cart: Cart) -> None:
            """
            Assign the requested quantity to the matching item.
            """

            cart.items[
                self._item_index(cart, item_id)
            ].quantity = request.quantity

        return self._modify(customer_id, user, update_item)


    # ============================================================
    # Cart Item Removal
    # ============================================================

    def remove(
        self,
        customer_id: str,
        user: dict,
        item_id: str,
    ) -> Cart:
        """
        Remove an individual item from a shopping cart.

        Args:
            customer_id: Unique identifier of the customer.
            user: Authenticated user's account information.
            item_id: Identifier of the cart item to remove.

        Returns:
            The updated shopping cart.

        Raises:
            CartForbidden: If the user cannot access the cart.
            CartNotFound: If the cart or requested item is missing.
        """

        def remove_item(cart: Cart) -> None:
            """
            Remove the requested item and reset an empty cart's
            restaurant association.
            """

            del cart.items[self._item_index(cart, item_id)]

            # An empty cart must be available for orders from
            # a different restaurant.
            if not cart.items:
                cart.restaurant_id = None

        return self._modify(customer_id, user, remove_item)


    # ============================================================
    # Cart Clearing
    # ============================================================

    def clear(self, customer_id: str, user: dict) -> Cart:
        """
        Remove all items from a customer's shopping cart.

        Args:
            customer_id: Unique identifier of the customer.
            user: Authenticated user's account information.

        Returns:
            The empty shopping cart.

        Raises:
            CartForbidden: If the user cannot access the cart.
            CartNotFound: If no active cart exists.

        Clearing a cart preserves its identifier and customer
        association while removing its contents and restaurant
        association.
        """

        def clear_items(cart: Cart) -> None:
            """
            Remove all cart items and reset the restaurant.
            """

            cart.items.clear()
            cart.restaurant_id = None

        return self._modify(customer_id, user, clear_items)


    # ============================================================
    # Cart Item Lookup
    # ============================================================

    @staticmethod
    def _item_index(cart: Cart, item_id: str) -> int:
        """
        Find the position of an item within a shopping cart.

        Args:
            cart: Cart containing the collection of items.
            item_id: Identifier of the requested menu item.

        Returns:
            Index of the matching item in the cart's item list.

        Raises:
            CartNotFound: If no matching item exists.
        """

        for index, item in enumerate(cart.items):
            if item.item_id == item_id:
                return index

        raise CartNotFound("Cart item not found")
