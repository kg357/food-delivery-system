
"""
Pydantic schemas for restaurant menu items.

This module defines:
    - MenuItemCreate: Validates menu item creation requests.
    - MenuItem: Represents a complete menu item record.
    - MenuItemUpdate: Validates partial menu item updates.

Separate creation and update models define which menu item
properties clients may supply, while the complete model
includes identifiers assigned by the backend.
"""


from pydantic import BaseModel, Field


# ============================================================
# Menu Item Creation
# ============================================================

class MenuItemCreate(BaseModel):
    """
    Validate information submitted when creating a menu item.

    Fields:
        name: Required, nonempty item name.
        description: Required text describing the item.
        price: Required, non-negative item price.
        available: Whether the item is available, defaulting
            to True.

    Menu item and restaurant identifiers are assigned separately
    rather than declared as fields in this creation model.
    """

    name: str = Field(min_length=1)
    description: str
    price: float = Field(ge=0)
    available: bool = True


# ============================================================
# Menu Item Response
# ============================================================

class MenuItem(MenuItemCreate):
    """
    Represent a complete menu item record.

    Inheriting from MenuItemCreate provides the name,
    description, price, and availability fields along with
    their associated validation rules.

    Additional fields:
        id: Unique identifier of the menu item.
        restaurant_id: Identifier of the associated restaurant.

    Inheritance avoids duplicating shared field definitions
    between creation and response models.
    """

    id: str
    restaurant_id: int


# ============================================================
# Menu Item Updates
# ============================================================

class MenuItemUpdate(BaseModel):
    """
    Validate partial updates to an existing menu item.

    All fields may be omitted, allowing clients to supply
    only the properties they wish to modify.

    Non-null values must satisfy their associated validation
    rules. Explicit null values are also accepted by this model.

    Menu item and restaurant identifiers are not declared
    as editable fields.
    """

    # Optional fields allow partial update requests without
    # requiring clients to resubmit unchanged information.
    name: str | None = Field(default=None, min_length=1)
    description: str | None = None
    price: float | None = Field(default=None, ge=0)
    available: bool | None = None
