
"""
Tests for the restaurant menu API routes.

These tests verify:
    - Successful menu item creation.
    - Successful menu item updates.
    - Rejection of invalid menu item information.
    - Handling nonexistent restaurants and menu items.
    - Retrieving restaurant menu collections.
    - Handling restaurants without menu items.
    - Retrieving individual menu items.
    - Enforcing restaurant and menu item associations.

The actual menu service and repository functions are used
with temporary JSON storage.

A shared client factory redirects all menu operations to
isolated storage paths, reducing duplicated test setup and
preventing modifications to development data.

Restaurant association checks are distinct from user
authentication and restaurant ownership authorization.
"""


import json

import pytest

from app.api.routes import menu as menu_routes
from app.services.menu_service import (
    add_menu_item,
    edit_menu_item,
    get_menu_for_restaurant,
    get_menu_item_for_restaurant,
)


# ============================================================
# Test Client Factory
# ============================================================

@pytest.fixture
def menu_client_factory(api_client, monkeypatch):
    """
    Provide a factory for constructing isolated menu clients.

    Args:
        monkeypatch: Pytest fixture used to temporarily
            replace the service functions used by routes.

    Returns:
        A callable that accepts restaurant and menu item
        storage paths and returns a configured test client.

    Each service replacement delegates to the actual menu
    service while supplying alternative storage paths.

    This allows route, service, and repository behaviour to
    be tested together without accessing development data.
    """

    def create_client(restaurants_file, menu_items_file):
        """
        Configure all menu operations to use isolated storage.

        Args:
            restaurants_file: Temporary restaurant storage path.
            menu_items_file: Temporary menu item storage path.

        Returns:
            A FastAPI TestClient using the supplied storage.
        """

        def isolated_add(restaurant_id, item_data):
            """Create a menu item using temporary storage."""

            return add_menu_item(
                restaurant_id=restaurant_id,
                item_data=item_data,
                restaurants_path=restaurants_file,
                menu_items_path=menu_items_file,
            )

        def isolated_edit(restaurant_id, item_id, updates):
            """Update a menu item using temporary storage."""

            return edit_menu_item(
                restaurant_id=restaurant_id,
                item_id=item_id,
                updates=updates,
                restaurants_path=restaurants_file,
                menu_items_path=menu_items_file,
            )

        def isolated_get_menu(restaurant_id):
            """Retrieve a restaurant's isolated menu."""

            return get_menu_for_restaurant(
                restaurant_id,
                restaurants_path=restaurants_file,
                menu_items_path=menu_items_file,
            )

        def isolated_get_item(restaurant_id, item_id):
            """Retrieve an individual isolated menu item."""

            return get_menu_item_for_restaurant(
                restaurant_id,
                item_id,
                restaurants_path=restaurants_file,
                menu_items_path=menu_items_file,
            )

        # Redirect every menu route to the same temporary
        # restaurant and menu storage files.
        monkeypatch.setattr(
            menu_routes,
            "add_menu_item",
            isolated_add,
        )

        monkeypatch.setattr(
            menu_routes,
            "edit_menu_item",
            isolated_edit,
        )

        monkeypatch.setattr(
            menu_routes,
            "get_menu_for_restaurant",
            isolated_get_menu,
        )

        monkeypatch.setattr(
            menu_routes,
            "get_menu_item_for_restaurant",
            isolated_get_item,
        )

        return api_client
    
    return create_client


# ============================================================
# Menu Test Fixtures
# ============================================================

@pytest.fixture
def empty_menu_client(tmp_path, menu_client_factory):
    """
    Provide a client for tests requiring an empty menu.

    Temporary storage contains one existing restaurant
    and an empty menu item collection.

    This fixture supports menu creation, input validation,
    and missing menu item tests.
    """

    restaurants_file = tmp_path / "restaurants.json"
    menu_items_file = tmp_path / "menu_items.json"

    restaurants_file.write_text(
        json.dumps([
            {
                "id": 1,
                "name": "Test Restaurant",
            },
        ]),
        encoding="utf-8",
    )

    menu_items_file.write_text(
        "[]",
        encoding="utf-8",
    )

    return menu_client_factory(
        restaurants_file,
        menu_items_file,
    )


@pytest.fixture
def populated_menu_client(data_files, menu_client_factory):
    """
    Provide a client using the shared restaurant and menu data.

    The data_files fixture supplies three sample restaurants
    and three associated menu items in temporary JSON storage.

    This fixture supports menu browsing, individual item
    retrieval, and restaurant association tests.
    """

    restaurants_file, menu_items_file = data_files

    return menu_client_factory(
        restaurants_file,
        menu_items_file,
    )


# ============================================================
# Menu Item Creation
# ============================================================

def test_create_menu_item_success(empty_menu_client):
    """
    Verify that a valid creation request returns HTTP 201.

    The response should contain the expected item name,
    restaurant association, and a generated identifier.
    """

    response = empty_menu_client.post(
        "/restaurants/1/menu",
        json={
            "name": "Burger",
            "description": "Beef burger",
            "price": 12.99,
            "available": True,
        },
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Burger"
    assert response.json()["restaurant_id"] == 1
    assert "id" in response.json()


def test_create_menu_item_restaurant_not_found(
    empty_menu_client,
):
    """
    Verify that menu items cannot be created for
    nonexistent restaurants.

    Restaurant 99 is absent from the isolated test data,
    so the endpoint should return HTTP 404.
    """

    response = empty_menu_client.post(
        "/restaurants/99/menu",
        json={
            "name": "Burger",
            "description": "Beef burger",
            "price": 12.99,
            "available": True,
        },
    )

    assert response.status_code == 404


# ============================================================
# Menu Item Creation Validation
# ============================================================

def test_create_menu_item_invalid_price(empty_menu_client):
    """
    Verify that menu creation rejects negative prices.

    The request should fail schema validation and return
    HTTP 422 before the menu item is created.
    """

    response = empty_menu_client.post(
        "/restaurants/1/menu",
        json={
            "name": "Burger",
            "description": "Beef burger",
            "price": -5,
            "available": True,
        },
    )

    assert response.status_code == 422


# ============================================================
# Menu Item Updates
# ============================================================

def test_patch_menu_item(tmp_path, menu_client_factory):
    """
    Verify that a valid update modifies an existing menu item.

    Temporary storage contains a menu item with a price
    of 12.99.

    Updating the price should change both the returned
    record and the persisted record while preserving the
    item's name and identifier in the response.
    """

    restaurants_file = tmp_path / "restaurants.json"
    menu_items_file = tmp_path / "menu_items.json"

    # Establish the restaurant and menu item required
    # for the update operation.
    restaurants_file.write_text(
        json.dumps([
            {
                "id": 1,
                "name": "Burger Place",
            },
        ]),
        encoding="utf-8",
    )

    menu_items_file.write_text(
        json.dumps([
            {
                "id": "item-123",
                "restaurant_id": 1,
                "name": "Burger",
                "description": "Beef burger",
                "price": 12.99,
                "available": True,
            },
        ]),
        encoding="utf-8",
    )

    client = menu_client_factory(
        restaurants_file,
        menu_items_file,
    )

    response = client.patch(
        "/restaurants/1/menu/item-123",
        json={"price": 14.99},
    )

    assert response.status_code == 200
    assert response.json()["price"] == 14.99
    assert response.json()["name"] == "Burger"
    assert response.json()["id"] == "item-123"

    # Read the storage file directly to confirm that
    # the requested price change was persisted.
    saved_items = json.loads(menu_items_file.read_text())

    assert saved_items[0]["price"] == 14.99


def test_patch_menu_item_not_found(empty_menu_client):
    """
    Verify that updating a nonexistent menu item returns 404.

    The associated restaurant exists, but its menu contains
    no items.

    The endpoint should return a descriptive missing-item
    error rather than create a new menu item.
    """

    response = empty_menu_client.patch(
        "/restaurants/1/menu/nonexistent",
        json={"price": 14.99},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Menu item not found"


# ============================================================
# Menu Item Update Validation
# ============================================================

def test_patch_menu_item_negative_price(empty_menu_client):
    """
    Verify that menu item updates reject negative prices.

    Invalid request data should produce HTTP 422 rather
    than proceed to menu item retrieval or modification.
    """

    response = empty_menu_client.patch(
        "/restaurants/1/menu/item-123",
        json={"price": -6},
    )

    assert response.status_code == 422


# ============================================================
# Restaurant Menu Retrieval
# ============================================================

def test_browse_route_returns_menu_with_status_200(
    populated_menu_client,
):
    """
    Verify that a restaurant's complete menu can be retrieved.

    Restaurant 1 has two associated menu items in the
    shared test data.

    The response should contain both items and exclude
    items associated with other restaurants.
    """

    response = populated_menu_client.get(
        "/restaurants/1/menu"
    )

    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == [
        "Burger",
        "Fries",
    ]


def test_browse_route_unknown_restaurant_returns_404(
    populated_menu_client,
):
    """
    Verify that requesting a nonexistent restaurant's menu
    returns HTTP 404.

    A nonexistent restaurant must be distinguished from
    an existing restaurant with an empty menu.
    """

    response = populated_menu_client.get(
        "/restaurants/99/menu"
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Restaurant not found"
    }


def test_browse_route_restaurant_with_no_menu_returns_empty_list(
    populated_menu_client,
):
    """
    Verify that an existing restaurant with no menu items
    returns an empty collection.

    Restaurant 3 exists but has no associated menu items.

    The endpoint should return HTTP 200 rather than HTTP 404.
    """

    response = populated_menu_client.get(
        "/restaurants/3/menu"
    )

    assert response.status_code == 200
    assert response.json() == []


def test_browse_route_non_numeric_restaurant_id_returns_422(
    populated_menu_client,
):
    """
    Verify that restaurant identifiers must be valid integers.

    An identifier containing nonnumeric characters should
    fail path parameter validation and produce HTTP 422.
    """

    response = populated_menu_client.get(
        "/restaurants/abc/menu"
    )

    assert response.status_code == 422


# ============================================================
# Individual Menu Item Retrieval
# ============================================================

def test_item_details_route_returns_item_with_status_200(
    populated_menu_client,
):
    """
    Verify that an individual menu item can be retrieved.

    Restaurant 1 and item 'item-a' identify the same
    stored menu item record.
    """

    response = populated_menu_client.get(
        "/restaurants/1/menu/item-a"
    )

    assert response.status_code == 200
    assert response.json()["id"] == "item-a"
    assert response.json()["name"] == "Burger"


def test_item_details_route_unknown_restaurant_returns_404(
    populated_menu_client,
):
    """
    Verify that retrieving an item through a nonexistent
    restaurant returns HTTP 404.
    """

    response = populated_menu_client.get(
        "/restaurants/99/menu/item-a"
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Restaurant not found"
    }


def test_item_details_route_unknown_item_returns_404(
    populated_menu_client,
):
    """
    Verify that requesting a nonexistent menu item returns 404.

    The associated restaurant exists, but the requested
    menu item identifier is not present in storage.
    """

    response = populated_menu_client.get(
        "/restaurants/1/menu/does-not-exist"
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Menu item not found"
    }


def test_item_details_route_item_of_another_restaurant_returns_404(
    populated_menu_client,
):
    """
    Verify that menu retrieval respects restaurant associations.

    Item 'item-a' belongs to Restaurant 1. Requesting
    the item through Restaurant 2 must return HTTP 404.

    This verifies stored restaurant and item relationships,
    rather than user ownership authorization.
    """

    response = populated_menu_client.get(
        "/restaurants/2/menu/item-a"
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Menu item not found"
    }
