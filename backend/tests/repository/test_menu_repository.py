
"""
Tests for the menu repository layer.

The menu repository is responsible for creating, updating,
saving, and retrieving menu items from JSON storage.

These tests verify:
    - Creating and persisting menu items.
    - Updating existing menu items.
    - Preserving unchanged menu item properties.
    - Preventing updates through incorrect restaurant identifiers.
    - Retrieving items associated with a specific restaurant.
    - Handling restaurants without menu items.
    - Retrieving individual menu items by their identifiers.
    - Handling unknown items and incorrect restaurant associations.

All tests use temporary JSON files to avoid modifying
the application's development menu data.

Restaurant and menu item associations are tested independently
of user authentication and authorization.
"""


from app.repositories.menu_repository import (
    create_menu_item,
    load_menu_item_by_id,
    load_menu_items,
    load_menu_items_by_restaurant,
    save_menu_items,
    update_menu_item,
)


# ============================================================
# Menu Item Creation
# ============================================================

def test_create_menu_item(tmp_path):
    """
    Verify that a new menu item is created and saved correctly.

    The repository should generate an item identifier, associate
    the item with the specified restaurant, and persist its data.

    The saved record should contain the same identifier as the
    returned record and retain the expected name and restaurant
    association.
    """

    test_file = tmp_path / "menu_items.json"

    # Initialize storage with an empty menu collection.
    save_menu_items([], test_file)

    new_item = create_menu_item(
        restaurant_id=1,
        item_data={
            "name": "Burger",
            "description": "Beef burger",
            "price": 12.99,
            "available": True,
        },
        path=test_file,
    )

    # Reload the collection from storage to confirm that
    # the newly created menu item was persisted.
    saved_items = load_menu_items(test_file)

    assert len(saved_items) == 1
    assert saved_items[0]["id"] == new_item["id"]
    assert saved_items[0]["name"] == "Burger"
    assert saved_items[0]["restaurant_id"] == 1


# ============================================================
# Menu Item Updates
# ============================================================

def test_update_menu_item(tmp_path):
    """
    Verify that an existing menu item's information can be updated.

    Updating the price should modify both the returned record
    and the persisted record.

    The original name and identifier should remain unchanged
    in persistent storage.
    """

    test_file = tmp_path / "menu_items.json"

    original_item = {
        "id": "item-123",
        "restaurant_id": 1,
        "name": "Burger",
        "description": "Beef burger",
        "price": 12.99,
        "available": True,
    }

    save_menu_items([original_item], test_file)

    updated_item = update_menu_item(
        restaurant_id=1,
        item_id="item-123",
        updates={"price": 14.99},
        path=test_file,
    )

    # Reload the collection to verify that the updated
    # price was written to persistent storage.
    saved_items = load_menu_items(test_file)

    assert updated_item["price"] == 14.99
    assert saved_items[0]["price"] == 14.99

    # Properties omitted from the update must retain
    # their original values in persistent storage.
    assert saved_items[0]["name"] == "Burger"
    assert saved_items[0]["id"] == "item-123"


def test_update_menu_item_wrong_restaurant(tmp_path):
    """
    Verify that an item cannot be updated through another restaurant.

    The repository should return None when the supplied
    restaurant identifier does not match the item's stored
    restaurant association.

    The rejected update must not modify the item's stored price.
    """

    test_file = tmp_path / "menu_items.json"

    original_item = {
        "id": "item-456",
        "restaurant_id": 1,
        "name": "Burger",
        "description": "Beef burger",
        "price": 12.99,
        "available": True,
    }

    save_menu_items([original_item], test_file)

    # Attempt to update an item belonging to Restaurant 1
    # through Restaurant 2.
    updated_item = update_menu_item(
        restaurant_id=2,
        item_id="item-456",
        updates={"price": 14.99},
        path=test_file,
    )

    assert updated_item is None

    # Confirm that the rejected update did not change
    # the original item's stored price.
    assert load_menu_items(test_file)[0]["price"] == 12.99


# ============================================================
# Restaurant Menu Retrieval
# ============================================================

def test_repository_returns_only_items_for_that_restaurant(data_files):
    """
    Verify that menu retrieval is restricted to one restaurant.

    Restaurant 1 has two menu items in the shared test data.
    Menu items belonging to other restaurants must not
    be included in the returned collection.
    """

    # Only the temporary menu item storage file is required.
    _, menu_items_file = data_files

    items = load_menu_items_by_restaurant(
        1,
        menu_items_file,
    )

    assert [item["name"] for item in items] == ["Burger", "Fries"]


def test_repository_returns_empty_list_when_restaurant_has_no_items(data_files):
    """
    Verify that a restaurant without menu items returns an empty list.

    Restaurant 3 exists in the shared test data but has
    no associated menu item records.
    """

    _, menu_items_file = data_files

    assert load_menu_items_by_restaurant(
        3,
        menu_items_file,
    ) == []


# ============================================================
# Individual Menu Item Retrieval
# ============================================================

def test_repository_finds_item_by_id(data_files):
    """
    Verify that a specific menu item can be retrieved by ID.

    Both the restaurant identifier and menu item identifier
    must correspond to the same stored record.
    """

    _, menu_items_file = data_files

    item = load_menu_item_by_id(
        1,
        "item-a",
        menu_items_file,
    )

    assert item["name"] == "Burger"


def test_repository_returns_none_for_unknown_item_id(data_files):
    """
    Verify that an unknown menu item identifier returns None.

    The repository does not raise an HTTP error when an item
    cannot be found. Missing-resource handling is delegated
    to the service layer.
    """

    _, menu_items_file = data_files

    assert load_menu_item_by_id(
        1,
        "does-not-exist",
        menu_items_file,
    ) is None


def test_repository_returns_none_for_item_of_another_restaurant(data_files):
    """
    Verify that an item cannot be retrieved through another restaurant.

    Menu item 'item-a' belongs to Restaurant 1. Requesting
    the item through Restaurant 2 must therefore return None.

    Matching the menu item identifier alone is insufficient
    when its restaurant association does not match.
    """

    _, menu_items_file = data_files

    assert load_menu_item_by_id(
        2,
        "item-a",
        menu_items_file,
    ) is None
