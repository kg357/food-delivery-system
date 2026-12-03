
"""
Repository functions for menu item data persistence.

The menu repository is responsible for:
    - Loading and saving menu item records.
    - Creating menu items with unique identifiers.
    - Updating existing menu items.
    - Retrieving all menu items associated with a restaurant.
    - Retrieving individual menu items by their identifiers.

Menu items are associated with restaurants through the
restaurant_id field.

The repository handles data access and persistence, while
business-level validation and authorization are handled
by the service layer.

Optional storage paths allow tests to use isolated JSON
files without modifying the application's development data.
"""


import json
from pathlib import Path
from uuid import uuid4

from app.core.config import MENU_ITEMS_FILE


# ============================================================
# Menu Item Data Loading and Persistence
# ============================================================

def load_menu_items(path: Path = MENU_ITEMS_FILE) -> list[dict]:
    """
    Load all menu item records from JSON storage.

    Args:
        path: Location of the menu items JSON file.

    Returns:
        A list of dictionaries representing stored menu items.

    Raises:
        FileNotFoundError: If the storage file does not exist.
        json.JSONDecodeError: If the file contains invalid JSON.
    """

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_menu_items(
    items: list[dict],
    path: Path = MENU_ITEMS_FILE,
) -> None:
    """
    Persist the complete collection of menu item records.

    Args:
        items: List of menu item dictionaries to save.
        path: Destination JSON file.

    This operation replaces the contents of the existing
    storage file with the supplied collection.
    """

    # Indentation keeps stored records human-readable
    # during development and debugging.
    with path.open("w", encoding="utf-8") as file:
        json.dump(items, file, indent=4)


# ============================================================
# Menu Item Creation
# ============================================================

def create_menu_item(
    restaurant_id: int,
    item_data: dict,
    path: Path = MENU_ITEMS_FILE,
) -> dict:
    """
    Create and persist a new menu item for a restaurant.

    Args:
        restaurant_id: Identifier of the associated restaurant.
        item_data: Validated menu item information.
        path: Location of the menu items JSON file.

    Returns:
        A dictionary representing the newly created menu item,
        including its generated ID and associated restaurant ID.

    The caller is responsible for verifying that the restaurant
    exists and that the menu item information is valid.
    """

    # Load existing records so they are preserved when saving.
    items = load_menu_items(path)

    # Assign identifiers after unpacking item_data so that
    # server-managed values take precedence over supplied data.
    new_item = {
        **item_data,
        "id": str(uuid4()),
        "restaurant_id": restaurant_id,
    }

    items.append(new_item)

    # Persist the complete updated menu collection.
    save_menu_items(items, path)

    return new_item


# ============================================================
# Menu Item Updates
# ============================================================

def update_menu_item(
    restaurant_id: int,
    item_id: str,
    updates: dict,
    path: Path = MENU_ITEMS_FILE,
) -> dict | None:
    """
    Update an existing menu item associated with a restaurant.

    Args:
        restaurant_id: Identifier of the associated restaurant.
        item_id: Unique identifier of the menu item to update.
        updates: Dictionary containing the requested changes.
        path: Location of the menu items JSON file.

    Returns:
        The updated menu item dictionary if a match is found.
        None if no item matches both supplied identifiers.

    Both identifiers must match to prevent an item from being
    updated through an unrelated restaurant.

    The caller is responsible for validating the supplied
    updates and enforcing authorization restrictions.
    """

    items = load_menu_items(path)

    for item in items:
        if (
            item["id"] == item_id
            and item["restaurant_id"] == restaurant_id
        ):
            # Apply only the supplied changes, preserving
            # all unspecified menu item properties.
            item.update(updates)

            save_menu_items(items, path)

            return item

    return None


# ============================================================
# Restaurant Menu Retrieval
# ============================================================

def load_menu_items_by_restaurant(
    restaurant_id: int,
    path: Path = MENU_ITEMS_FILE,
) -> list[dict]:
    """
    Retrieve all menu items associated with a restaurant.

    Args:
        restaurant_id: Identifier of the requested restaurant.
        path: Location of the menu items JSON file.

    Returns:
        A list of matching menu item dictionaries.

        An empty list if no menu items are associated with
        the supplied restaurant identifier.
    """

    items = load_menu_items(path)

    return [
        item
        for item in items
        if item["restaurant_id"] == restaurant_id
    ]


# ============================================================
# Individual Menu Item Retrieval
# ============================================================

def load_menu_item_by_id(
    restaurant_id: int,
    item_id: str,
    path: Path = MENU_ITEMS_FILE,
) -> dict | None:
    """
    Retrieve a specific menu item associated with a restaurant.

    Args:
        restaurant_id: Identifier of the associated restaurant.
        item_id: Unique identifier of the requested menu item.
        path: Location of the menu items JSON file.

    Returns:
        The matching menu item dictionary if found.

        None if the item does not exist or is associated
        with a different restaurant.
    """

    items = load_menu_items(path)

    # Match both identifiers to ensure the item belongs
    # to the requested restaurant.
    for item in items:
        if (
            item["id"] == item_id
            and item["restaurant_id"] == restaurant_id
        ):
            return item

    return None
