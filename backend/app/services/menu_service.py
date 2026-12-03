
"""
Business logic for restaurant menu management.

The menu service coordinates the restaurant and menu
repositories to enforce rules governing menu operations.

Its responsibilities include:
    - Verifying that restaurants exist before menu operations.
    - Creating menu items for existing restaurants.
    - Updating menu items associated with a restaurant.
    - Retrieving complete restaurant menus.
    - Retrieving individual menu items.

Restaurant and menu item associations are verified before
individual items are retrieved or modified.

The repository layer handles persistent storage, while
the API layer handles HTTP requests, request validation,
authorization, and the translation of service errors into
HTTP responses.

Alternative storage paths allow tests to operate independently
of the application's development data.
"""


from pathlib import Path

from app.core.config import MENU_ITEMS_FILE, RESTAURANTS_FILE
from app.repositories.menu_repository import (
    create_menu_item,
    load_menu_item_by_id,
    load_menu_items_by_restaurant,
    update_menu_item,
)
from app.repositories.restaurant_repository import (
    load_restaurant_by_id,
    load_restaurants,
)


# ============================================================
# Menu Item Creation
# ============================================================

def add_menu_item(
    restaurant_id: int,
    item_data: dict,
    restaurants_path: Path | None = None,
    menu_items_path: Path | None = None,
) -> dict:
    """
    Create and persist a menu item for an existing restaurant.

    Args:
        restaurant_id: Identifier of the restaurant receiving
            the new menu item.
        item_data: Validated menu item information.
        restaurants_path: Optional alternative restaurant
            storage path.
        menu_items_path: Optional alternative menu item
            storage path.

    Returns:
        A dictionary representing the newly created menu item,
        including its generated ID and associated restaurant ID.

    Raises:
        ValueError: If the requested restaurant does not exist.

    The restaurant must exist before an associated menu item
    can be created.

    Menu item identifier generation and persistence are
    delegated to the menu repository.
    """

    # Use configured storage paths when alternatives
    # have not been supplied by the caller.
    if restaurants_path is None:
        restaurants_path = RESTAURANTS_FILE

    if menu_items_path is None:
        menu_items_path = MENU_ITEMS_FILE

    restaurants = load_restaurants(restaurants_path)

    # Prevent the creation of menu items associated with
    # nonexistent restaurant records.
    restaurant_exists = any(
        restaurant["id"] == restaurant_id
        for restaurant in restaurants
    )

    if not restaurant_exists:
        raise ValueError("Restaurant not found")

    return create_menu_item(
        restaurant_id=restaurant_id,
        item_data=item_data,
        path=menu_items_path,
    )


# ============================================================
# Menu Item Updates
# ============================================================

def edit_menu_item(
    restaurant_id: int,
    item_id: str,
    updates: dict,
    restaurants_path: Path = RESTAURANTS_FILE,
    menu_items_path: Path = MENU_ITEMS_FILE,
) -> dict:
    """
    Update an existing menu item associated with a restaurant.

    Args:
        restaurant_id: Identifier of the associated restaurant.
        item_id: Unique identifier of the menu item to update.
        updates: Dictionary containing the requested changes.
        restaurants_path: Location of restaurant JSON storage.
        menu_items_path: Location of menu item JSON storage.

    Returns:
        A dictionary representing the updated menu item.

    Raises:
        ValueError:
            "Restaurant not found" if the restaurant does
                not exist.
            "Menu item not found" if the requested item does
                not exist or belongs to another restaurant.

    Both the restaurant identifier and menu item identifier
    must correspond to the associated records.

    The caller is responsible for supplying validated updates
    and enforcing the necessary authorization requirements.
    """

    restaurants = load_restaurants(restaurants_path)

    # Verify that the associated restaurant exists before
    # attempting to modify one of its menu items.
    if not any(r["id"] == restaurant_id for r in restaurants):
        raise ValueError("Restaurant not found")

    # The repository matches both identifiers and applies
    # the requested changes to the matching record.
    updated_item = update_menu_item(
        restaurant_id=restaurant_id,
        item_id=item_id,
        updates=updates,
        path=menu_items_path,
    )

    if updated_item is None:
        raise ValueError("Menu item not found")

    return updated_item


# ============================================================
# Restaurant Menu Retrieval
# ============================================================

def get_menu_for_restaurant(
    restaurant_id: int,
    restaurants_path: Path = RESTAURANTS_FILE,
    menu_items_path: Path = MENU_ITEMS_FILE,
) -> list[dict]:
    """
    Retrieve all menu items associated with a restaurant.

    Args:
        restaurant_id: Identifier of the requested restaurant.
        restaurants_path: Location of restaurant JSON storage.
        menu_items_path: Location of menu item JSON storage.

    Returns:
        A list of menu item dictionaries associated with
        the requested restaurant.

        An empty list if the restaurant exists but does
        not contain any menu items.

    Raises:
        ValueError: If the requested restaurant does not exist.

    Restaurant existence is verified independently of menu
    contents so a nonexistent restaurant can be distinguished
    from an existing restaurant with an empty menu.
    """

    if load_restaurant_by_id(
        restaurant_id,
        restaurants_path,
    ) is None:
        raise ValueError("Restaurant not found")

    return load_menu_items_by_restaurant(
        restaurant_id,
        menu_items_path,
    )


# ============================================================
# Individual Menu Item Retrieval
# ============================================================

def get_menu_item_for_restaurant(
    restaurant_id: int,
    item_id: str,
    restaurants_path: Path = RESTAURANTS_FILE,
    menu_items_path: Path = MENU_ITEMS_FILE,
) -> dict:
    """
    Retrieve an individual menu item associated with a restaurant.

    Args:
        restaurant_id: Identifier of the associated restaurant.
        item_id: Unique identifier of the requested menu item.
        restaurants_path: Location of restaurant JSON storage.
        menu_items_path: Location of menu item JSON storage.

    Returns:
        The matching menu item dictionary.

    Raises:
        ValueError:
            "Restaurant not found" if the restaurant does
                not exist.
            "Menu item not found" if the requested item does
                not exist or belongs to another restaurant.

    This operation verifies the association between the
    restaurant and menu item but does not independently
    determine whether the item is available for purchase.
    """

    # Verify restaurant existence before retrieving
    # the associated menu item.
    if load_restaurant_by_id(
        restaurant_id,
        restaurants_path,
    ) is None:
        raise ValueError("Restaurant not found")

    # The repository matches both identifiers to prevent
    # retrieving an item through an unrelated restaurant.
    item = load_menu_item_by_id(
        restaurant_id,
        item_id,
        menu_items_path,
    )

    if item is None:
        raise ValueError("Menu item not found")

    return item
