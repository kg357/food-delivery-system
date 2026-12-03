
"""
FastAPI routes for restaurant menu management.

This module provides endpoints for creating, updating, and
retrieving menu items associated with restaurants.

Available endpoints:
    POST /restaurants/{restaurant_id}/menu:
        Create a new menu item.

    PATCH /restaurants/{restaurant_id}/menu/{item_id}:
        Update an existing menu item.

    GET /restaurants/{restaurant_id}/menu:
        Retrieve a restaurant's complete menu.

    GET /restaurants/{restaurant_id}/menu/{item_id}:
        Retrieve an individual menu item.

The route layer handles HTTP requests, validates incoming
data using Pydantic schemas, and translates service errors
into HTTP responses.

Restaurant existence and menu item associations are verified
by the menu service, while persistent storage is handled
by the repository layer.

These routes currently do not declare authentication or
restaurant ownership dependencies.
"""


from fastapi import APIRouter, HTTPException, status

from app.schemas.menu_item import (
    MenuItem,
    MenuItemCreate,
    MenuItemUpdate,
)
from app.services.menu_service import (
    add_menu_item,
    edit_menu_item,
    get_menu_for_restaurant,
    get_menu_item_for_restaurant,
)


# ============================================================
# Router Configuration
# ============================================================

router = APIRouter()


# ============================================================
# Menu Item Creation
# ============================================================

@router.post(
    "/restaurants/{restaurant_id}/menu",
    response_model=MenuItem,
    status_code=status.HTTP_201_CREATED,
    summary="Create a menu item",
    description=(
        "Create a menu item for an existing restaurant. "
        "The backend generates the item's unique identifier."
    ),
    responses={
        404: {"description": "Restaurant not found"},
        422: {"description": "Invalid request body or restaurant_id"},
    },
)
def create_menu_item_endpoint(
    restaurant_id: int,
    item: MenuItemCreate,
):
    """
    Create a menu item associated with an existing restaurant.

    Args:
        restaurant_id: Identifier of the restaurant receiving
            the new menu item.
        item: Validated menu item creation information.

    Returns:
        A dictionary representing the newly created menu item,
        serialized according to the MenuItem response model.

    HTTP Responses:
        201: The menu item was successfully created.
        404: The requested restaurant does not exist.
        422: The request failed schema validation.

    The menu service verifies restaurant existence and delegates
    identifier generation and persistence to the menu repository.
    """

    try:
        # Convert the validated request model into the
        # dictionary expected by the menu service.
        return add_menu_item(
            restaurant_id=restaurant_id,
            item_data=item.model_dump(),
        )

    except ValueError as error:
        # Translate a service-level error into an HTTP
        # missing-resource response.
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error


# ============================================================
# Menu Item Updates
# ============================================================

@router.patch(
    "/restaurants/{restaurant_id}/menu/{item_id}",
    response_model=MenuItem,
    summary="Update a menu item",
    description=(
        "Partially update an existing menu item. "
        "Only supplied, non-null fields are applied."
    ),
    responses={
        404: {
            "description": "Restaurant not found or menu item not found"
        },
        422: {"description": "Invalid request body or restaurant_id"},
    },
)
def edit_menu_item_endpoint(
    restaurant_id: int,
    item_id: str,
    item: MenuItemUpdate,
):
    """
    Update the editable properties of an existing menu item.

    Args:
        restaurant_id: Identifier of the associated restaurant.
        item_id: Unique identifier of the menu item being updated.
        item: Validated partial menu item update.

    Returns:
        A dictionary representing the updated menu item,
        serialized according to the MenuItem response model.

    HTTP Responses:
        200: The menu item was successfully updated.
        404: The restaurant or requested menu item does not exist.
        422: The request failed schema validation.

    Both identifiers must correspond to the same restaurant
    and menu item association.

    Only explicitly supplied, non-null properties are applied.
    Omitted properties and explicit null values do not replace
    existing menu item information.
    """

    try:
        # exclude_unset=True excludes omitted properties.
        # exclude_none=True excludes explicitly supplied nulls.
        #
        # Together, these options ensure that only supplied,
        # non-null values are passed to the service layer.
        return edit_menu_item(
            restaurant_id=restaurant_id,
            item_id=item_id,
            updates=item.model_dump(
                exclude_unset=True,
                exclude_none=True,
            ),
        )

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error


# ============================================================
# Restaurant Menu Retrieval
# ============================================================

@router.get(
    "/restaurants/{restaurant_id}/menu",
    response_model=list[MenuItem],
    summary="List restaurant menu items",
    description=(
        "Retrieve all menu items belonging to a restaurant. "
        "An existing restaurant without menu items returns an empty list."
    ),
    responses={
        404: {"description": "Restaurant not found"},
        422: {"description": "restaurant_id is not an integer"},
    },
)
def list_menu_items_endpoint(restaurant_id: int):
    """
    Retrieve all menu items associated with a restaurant.

    Args:
        restaurant_id: Identifier of the requested restaurant.

    Returns:
        A list of menu item dictionaries serialized according
        to the MenuItem response model.

        An empty list if the restaurant exists but does not
        contain any menu items.

    HTTP Responses:
        200: The restaurant menu was successfully retrieved.
        404: The requested restaurant does not exist.
        422: The restaurant identifier failed validation.

    Restaurant existence is verified independently of menu
    contents so that a nonexistent restaurant can be
    distinguished from an existing restaurant with an empty menu.
    """

    try:
        return get_menu_for_restaurant(restaurant_id)

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error


# ============================================================
# Individual Menu Item Retrieval
# ============================================================

@router.get(
    "/restaurants/{restaurant_id}/menu/{item_id}",
    response_model=MenuItem,
    summary="Get menu item details",
    description=(
        "Retrieve a specific menu item belonging to a restaurant "
        "using its unique item identifier."
    ),
    responses={
        404: {
            "description": "Restaurant not found or menu item not found"
        },
        422: {"description": "restaurant_id is not an integer"},
    },
)
def get_menu_item_endpoint(
    restaurant_id: int,
    item_id: str,
):
    """
    Retrieve an individual menu item associated with a restaurant.

    Args:
        restaurant_id: Identifier of the associated restaurant.
        item_id: Unique identifier of the requested menu item.

    Returns:
        A dictionary representing the requested menu item,
        serialized according to the MenuItem response model.

    HTTP Responses:
        200: The menu item was successfully retrieved.
        404: The restaurant or menu item does not exist, or the
            item belongs to another restaurant.
        422: The restaurant identifier failed validation.

    The service layer verifies restaurant existence and
    delegates the combined restaurant and menu item lookup
    to the menu repository.
    """

    try:
        return get_menu_item_for_restaurant(
            restaurant_id,
            item_id,
        )

    except ValueError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error
