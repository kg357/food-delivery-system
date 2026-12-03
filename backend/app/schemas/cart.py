
"""
Pydantic schemas for shopping carts and cart items.

This module defines:
    - CartItemCreate: Validates requests to add items to a cart.
    - CartQuantityUpdate: Validates changes to item quantities.
    - CartItem: Represents an individual item in a cart.
    - Cart: Represents a customer's active shopping cart.

Shared validation types enforce consistent restrictions
on item quantities and monetary values.

Item prices and cart totals are calculated dynamically
using computed fields rather than independently stored values.
"""


from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, computed_field


# ============================================================
# Shared Validation Types
# ============================================================

# Restrict item quantities to the maximum positive value
# representable by a signed 32-bit integer.
MAX_QUANTITY = 2_147_483_647

# Quantities must be positive integers within the permitted
# range. Strict validation prevents implicit type conversion.
Quantity = Annotated[
    int,
    Field(strict=True, gt=0, le=MAX_QUANTITY),
]

# Monetary values use Decimal to avoid floating-point
# representation errors during price calculations.
#
# Negative and non-finite monetary values are rejected.
Money = Annotated[
    Decimal,
    Field(ge=0, allow_inf_nan=False),
]


# ============================================================
# Cart Item Creation
# ============================================================

class CartItemCreate(BaseModel):
    """
    Validate requests to add a menu item to a shopping cart.

    The restaurant and item identifiers specify the menu item
    being requested.

    Quantity defaults to one when omitted. Additional fields
    are rejected so clients cannot supply their own prices
    or other cart item properties.
    """

    model_config = ConfigDict(extra="forbid")

    restaurant_id: int = Field(strict=True, gt=0)
    item_id: str = Field(min_length=1)
    quantity: Quantity = 1


# ============================================================
# Cart Item Quantity Updates
# ============================================================

class CartQuantityUpdate(BaseModel):
    """
    Validate changes to an existing cart item's quantity.

    Only the quantity may be supplied through this model.

    The shared Quantity type ensures that the same restrictions
    apply when adding items and updating existing quantities.
    """

    model_config = ConfigDict(extra="forbid")

    quantity: Quantity


# ============================================================
# Cart Item Response
# ============================================================

class CartItem(BaseModel):
    """
    Represent an individual item in a shopping cart.

    Each item contains its menu item identifier, display name,
    unit price, and requested quantity.

    The total price is calculated from the unit price and
    quantity to keep the displayed amount consistent with
    the current contents of the cart.
    """

    item_id: str
    name: str
    unit_price: Money
    quantity: Quantity

    @computed_field
    @property
    def total_price(self) -> Decimal:
        """
        Calculate the combined price of this cart item.

        Returns:
            The unit price multiplied by the requested quantity.

        The computed_field decorator includes the calculated
        value in serialized model output.
        """

        return self.unit_price * self.quantity


# ============================================================
# Shopping Cart Response
# ============================================================

class Cart(BaseModel):
    """
    Represent a customer's active shopping cart.

    Each cart is associated with a customer and may be
    associated with a restaurant.

    A cart without a restaurant association has a restaurant_id
    of None. Its collection of items defaults to an empty list.

    Subtotal and total values are calculated from the current
    cart contents.
    """

    id: str
    customer_id: str
    restaurant_id: int | None = None

    # Create a separate empty list for each new cart instance.
    items: list[CartItem] = Field(default_factory=list)

    @computed_field
    @property
    def subtotal(self) -> Decimal:
        """
        Calculate the combined price of all items in the cart.

        Returns:
            The sum of all individual cart item totals.

        An empty cart returns a Decimal value of zero.
        """

        # Begin with a Decimal value to maintain the monetary
        # data type even when the cart contains no items.
        return sum(
            (item.total_price for item in self.items),
            Decimal("0.00"),
        )

    @computed_field
    @property
    def total(self) -> Decimal:
        """
        Calculate the final total of the shopping cart.

        Returns:
            The current cart subtotal.

        No additional taxes, delivery fees, or discounts
        are applied by this model.
        """

        return self.subtotal
