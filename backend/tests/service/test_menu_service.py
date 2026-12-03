
"""
Tests for the menu service layer.

These tests verify:
    - Creating menu items for existing restaurants.
    - Assigning menu items to the correct restaurant.
    - Persistence of newly created menu items.
    - Rejection of menu creation for nonexistent restaurants.
    - Updating existing menu item information.
    - Preservation of unrelated menu item properties.
    - Rejection of updates targeting missing restaurants
      or menu items.
    - Restaurant-specific menu retrieval.
    - Handling empty restaurant menus.
    - Retrieval of individual menu items.
    - Enforcement of restaurant and menu item associations.

The actual menu service and repository implementations
are used with isolated temporary JSON storage.

Restaurant association checks verify relationships between
stored records. They do not authenticate users or establish
restaurant ownership authorization.
"""


import pytest

from app.repositories.menu_repository import load_menu_items
from app.services.menu_service import (
    add_menu_item,
    edit_menu_item,
    get_menu_for_restaurant,
    get_menu_item_for_restaurant,
)


# ============================================================
# Test Constants
# ============================================================

RESTAURANT_ID = 1
OTHER_RESTAURANT_ID = 2
EMPTY_RESTAURANT_ID = 3
MISSING_RESTAURANT_ID = 99

ITEM_ID = "item-a"
MISSING_ITEM_ID = "does-not-exist"


# ============================================================
# Test Fixtures
# ============================================================

@pytest.fixture
def empty_menu_files(restaurants_file, tmp_path):
    """
    Provide existing restaurants with empty menu storage.

    The shared restaurants_file fixture supplies valid
    restaurant records.

    An independent empty menu file allows menu creation
    and missing-item operations to be tested.
    """

    menu_items_file = tmp_path / "menu_items.json"

    menu_items_file.write_text(
        "[]",
        encoding="utf-8",
    )

    return restaurants_file, menu_items_file


@pytest.fixture
def new_menu_item():
    """
    Provide valid menu item creation information.

    Each test receives an independent dictionary so
    individual properties may be modified without
    affecting subsequent tests.
    """

    return {
        "name": "Burger",
        "description": "Beef burger",
        "price": 12.99,
        "available": True,
    }


# ============================================================
# Menu Item Creation
# ============================================================

def test_add_menu_item_existing_restaurant(
    empty_menu_files,
    new_menu_item,
):
    """
    Verify that a menu item can be created for an
    existing restaurant.

    The new record must contain the supplied properties,
    an item identifier, and the associated restaurant ID.

    The complete record must also be persisted.
    """

    restaurants_file, menu_items_file = empty_menu_files

    item = add_menu_item(
        restaurant_id=RESTAURANT_ID,
        item_data=new_menu_item,
        restaurants_path=restaurants_file,
        menu_items_path=menu_items_file,
    )

    assert item["name"] == "Burger"
    assert item["description"] == "Beef burger"
    assert item["price"] == 12.99
    assert item["available"] is True
    assert item["restaurant_id"] == RESTAURANT_ID
    assert item["id"]

    saved = load_menu_items(
        menu_items_file
    )

    assert len(saved) == 1
    assert saved[0] == item


def test_add_menu_item_preserves_existing_items(
    data_files,
    new_menu_item,
):
    """
    Verify that menu creation preserves existing menu records.

    Adding an item must append a new record without
    modifying existing items or reusing their identifiers.
    """

    restaurants_file, menu_items_file = data_files

    original = load_menu_items(
        menu_items_file
    )

    created = add_menu_item(
        restaurant_id=RESTAURANT_ID,
        item_data=new_menu_item,
        restaurants_path=restaurants_file,
        menu_items_path=menu_items_file,
    )

    saved = load_menu_items(
        menu_items_file
    )

    assert len(saved) == len(original) + 1
    assert saved[:-1] == original
    assert saved[-1] == created

    assert created["id"] not in {
        item["id"]
        for item in original
    }


def test_add_menu_item_nonexistent_restaurant(
    empty_menu_files,
    new_menu_item,
):
    """
    Verify that menu creation rejects unknown restaurants.

    A menu item must not be persisted when its associated
    restaurant does not exist.
    """

    restaurants_file, menu_items_file = empty_menu_files

    with pytest.raises(
        ValueError,
        match="Restaurant not found",
    ):
        add_menu_item(
            restaurant_id=MISSING_RESTAURANT_ID,
            item_data=new_menu_item,
            restaurants_path=restaurants_file,
            menu_items_path=menu_items_file,
        )

    assert load_menu_items(
        menu_items_file
    ) == []


# ============================================================
# Menu Item Updates
# ============================================================

def test_edit_menu_item(data_files):
    """
    Verify that updating an item modifies only supplied properties.

    The updated price must appear in both the returned
    record and persistent storage.

    Unrelated properties and other menu items must remain
    unchanged.
    """

    restaurants_file, menu_items_file = data_files

    original = load_menu_items(
        menu_items_file
    )

    result = edit_menu_item(
        restaurant_id=RESTAURANT_ID,
        item_id=ITEM_ID,
        updates={"price": 14.99},
        restaurants_path=restaurants_file,
        menu_items_path=menu_items_file,
    )

    expected = {
        **original[0],
        "price": 14.99,
    }

    assert result == expected
    assert result["name"] == "Burger"
    assert result["id"] == ITEM_ID

    saved = load_menu_items(
        menu_items_file
    )

    assert saved[0] == expected
    assert saved[1:] == original[1:]


def test_edit_menu_item_multiple_fields(data_files):
    """
    Verify that several menu item properties can be
    updated within one operation.
    """

    restaurants_file, menu_items_file = data_files

    original = load_menu_items(
        menu_items_file
    )

    changes = {
        "name": "Updated Burger",
        "description": "Updated description",
        "price": 15.99,
        "available": False,
    }

    result = edit_menu_item(
        restaurant_id=RESTAURANT_ID,
        item_id=ITEM_ID,
        updates=changes,
        restaurants_path=restaurants_file,
        menu_items_path=menu_items_file,
    )

    expected = {
        **original[0],
        **changes,
    }

    assert result == expected

    saved = load_menu_items(
        menu_items_file
    )

    assert saved[0] == expected
    assert saved[1:] == original[1:]


# ============================================================
# Rejected Menu Item Updates
# ============================================================

@pytest.mark.parametrize(
    ("restaurant_id", "item_id", "message"),
    [
        (
            OTHER_RESTAURANT_ID,
            ITEM_ID,
            "Menu item not found",
        ),
        (
            RESTAURANT_ID,
            MISSING_ITEM_ID,
            "Menu item not found",
        ),
        (
            MISSING_RESTAURANT_ID,
            ITEM_ID,
            "Restaurant not found",
        ),
    ],
    ids=[
        "incorrect-restaurant",
        "missing-item",
        "missing-restaurant",
    ],
)
def test_edit_menu_item_rejects_invalid_associations(
    data_files,
    restaurant_id,
    item_id,
    message,
):
    """
    Verify that invalid menu item updates are rejected.

    An update cannot proceed when:
        - The item belongs to another restaurant.
        - The item does not exist.
        - The restaurant does not exist.

    Rejected updates must preserve the complete menu
    item collection.
    """

    restaurants_file, menu_items_file = data_files

    original = load_menu_items(
        menu_items_file
    )

    with pytest.raises(
        ValueError,
        match=message,
    ):
        edit_menu_item(
            restaurant_id=restaurant_id,
            item_id=item_id,
            updates={"price": 14.99},
            restaurants_path=restaurants_file,
            menu_items_path=menu_items_file,
        )

    assert load_menu_items(
        menu_items_file
    ) == original


# ============================================================
# Restaurant Menu Retrieval
# ============================================================

@pytest.mark.parametrize(
    ("restaurant_id", "expected_names"),
    [
        (RESTAURANT_ID, ["Burger", "Fries"]),
        (OTHER_RESTAURANT_ID, ["Pizza"]),
        (EMPTY_RESTAURANT_ID, []),
    ],
    ids=[
        "multiple-items",
        "single-item",
        "empty-menu",
    ],
)
def test_service_returns_menu_for_existing_restaurant(
    data_files,
    restaurant_id,
    expected_names,
):
    """
    Verify that the service retrieves the correct restaurant menu.

    The shared restaurant and menu data supports retrieval
    of menus containing multiple items, one item, or no items.

    Items associated with unrelated restaurants must
    not appear in the returned collection.
    """

    restaurants_file, menu_items_file = data_files

    menu = get_menu_for_restaurant(
        restaurant_id,
        restaurants_file,
        menu_items_file,
    )

    assert isinstance(menu, list)

    assert [
        item["name"]
        for item in menu
    ] == expected_names

    assert all(
        item["restaurant_id"] == restaurant_id
        for item in menu
    )


def test_service_unknown_restaurant_menu_raises_error(
    data_files,
):
    """
    Verify that requesting a nonexistent restaurant's
    menu raises an appropriate exception.

    A nonexistent restaurant must be distinguished from
    an existing restaurant with an empty menu.
    """

    restaurants_file, menu_items_file = data_files

    with pytest.raises(
        ValueError,
        match="Restaurant not found",
    ):
        get_menu_for_restaurant(
            MISSING_RESTAURANT_ID,
            restaurants_file,
            menu_items_file,
        )


# ============================================================
# Individual Menu Item Retrieval
# ============================================================

def test_service_returns_requested_item(data_files):
    """
    Verify that individual menu item retrieval returns
    the requested restaurant and item association.
    """

    restaurants_file, menu_items_file = data_files

    item = get_menu_item_for_restaurant(
        RESTAURANT_ID,
        ITEM_ID,
        restaurants_file,
        menu_items_file,
    )

    assert item["id"] == ITEM_ID
    assert item["restaurant_id"] == RESTAURANT_ID
    assert item["name"] == "Burger"


# ============================================================
# Invalid Menu Item Retrieval
# ============================================================

@pytest.mark.parametrize(
    ("restaurant_id", "item_id", "message"),
    [
        (
            MISSING_RESTAURANT_ID,
            ITEM_ID,
            "Restaurant not found",
        ),
        (
            RESTAURANT_ID,
            MISSING_ITEM_ID,
            "Menu item not found",
        ),
        (
            OTHER_RESTAURANT_ID,
            ITEM_ID,
            "Menu item not found",
        ),
    ],
    ids=[
        "missing-restaurant",
        "missing-item",
        "incorrect-restaurant",
    ],
)
def test_service_rejects_invalid_item_retrieval(
    data_files,
    restaurant_id,
    item_id,
    message,
):
    """
    Verify that individual menu item retrieval rejects
    missing records and incorrect restaurant associations.

    The returned exception must distinguish a missing
    restaurant from a missing or incorrectly associated
    menu item.
    """

    restaurants_file, menu_items_file = data_files

    with pytest.raises(
        ValueError,
        match=message,
    ):
        get_menu_item_for_restaurant(
            restaurant_id,
            item_id,
            restaurants_file,
            menu_items_file,
        )
