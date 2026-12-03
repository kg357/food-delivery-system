
"""
FastAPI routes for restaurant management.

This module provides endpoints for browsing, retrieving,
creating, and updating restaurant records.

Available endpoints:
    GET /restaurants:
        Retrieve restaurants with optional search filters.

    GET /restaurants/{restaurant_id}:
        Retrieve an individual restaurant.

    POST /restaurants:
        Create a new restaurant.

    PATCH /restaurants/{restaurant_id}:
        Update an existing restaurant.

Restaurant retrieval endpoints are publicly accessible.

Restaurant creation and modification require authentication
with the restaurant owner role. Modification also requires
ownership of the requested restaurant.

Restaurant owner identifiers are obtained from authenticated
user information rather than supplied through request bodies.

Request validation and response structures are defined by
the restaurant schemas, while business logic and ownership
verification are delegated to the restaurant service.
"""


from fastapi import APIRouter, Depends, Query, status

from app.api.dependencies import RESTAURANT_OWNER, require_role
from app.schemas.restaurant import (
    Restaurant,
    RestaurantCreate,
    RestaurantUpdate,
)
from app.services.restaurant_service import (
    create_restaurant,
    get_all_restaurants,
    get_restaurant_by_id,
    update_restaurant,
)


# ============================================================
# Router Configuration
# ============================================================

router = APIRouter()


# ============================================================
# Restaurant Collection Retrieval and Filtering
# ============================================================

@router.get(
    "/restaurants",
    response_model=list[Restaurant],
    summary="List restaurants",
    description=(
        "Retrieve all restaurants, optionally filtering by "
        "cuisine and minimum rating."
    ),
)
def list_restaurants(
    cuisine: str | None = None,
    min_rating: float | None = Query(
        default=None,
        ge=0,
        le=5,
        description="Minimum restaurant rating, from 0 to 5.",
    ),
):
    """
    Retrieve restaurants matching the supplied search filters.

    Args:
        cuisine: Optional cuisine type. Matching is
            case-insensitive.
        min_rating: Optional minimum restaurant rating,
            between 0 and 5 inclusive.

    Returns:
        A list of Restaurant models matching all supplied
        search filters.

        An empty list if no restaurants satisfy the filters.

    HTTP Responses:
        200: Restaurants were successfully retrieved.
        422: A query parameter failed validation.

    Both filters may be supplied in the same request.
    When neither filter is supplied, all stored restaurants
    are returned.

    FastAPI validates the minimum rating before invoking
    the route handler. Filtering logic is delegated to
    the restaurant service.
    """

    return get_all_restaurants(
        cuisine=cuisine,
        min_rating=min_rating,
    )


# ============================================================
# Individual Restaurant Retrieval
# ============================================================

@router.get(
    "/restaurants/{restaurant_id}",
    response_model=Restaurant,
    summary="Get restaurant details",
    description="Retrieve a restaurant by its unique integer ID.",
)
def restaurant_details(restaurant_id: int):
    """
    Retrieve an individual restaurant by its unique identifier.

    Args:
        restaurant_id: Identifier of the requested restaurant.

    Returns:
        A Restaurant model representing the requested record.

    HTTP Responses:
        200: The restaurant was successfully retrieved.
        404: The requested restaurant does not exist.
        422: The restaurant identifier failed validation.

    FastAPI validates the restaurant identifier as an integer
    before invoking the route handler.

    Missing-resource errors are handled by the restaurant
    service.
    """

    return get_restaurant_by_id(restaurant_id)


# ============================================================
# Restaurant Creation
# ============================================================

@router.post(
    "/restaurants",
    response_model=Restaurant,
    status_code=status.HTTP_201_CREATED,
    summary="Create a restaurant",
    description=(
        "Create a restaurant using its name, cuisine, and address. "
        "The backend assigns its ID, owner ID, and initial rating."
    ),
)
def add_restaurant(
    restaurant_data: RestaurantCreate,
    user: dict = Depends(require_role(RESTAURANT_OWNER)),
):
    """
    Create a new restaurant for an authenticated owner.

    Args:
        restaurant_data: Validated restaurant creation information.
        user: Authenticated restaurant owner's account information.

    Returns:
        A Restaurant model representing the newly created
        restaurant.

    HTTP Responses:
        201: The restaurant was successfully created.
        401: Authentication credentials are missing or invalid.
        403: The user does not have the required account role
            or the associated account is inactive.
        422: The request failed schema validation.

    RestaurantCreate prevents clients from assigning protected
    properties such as restaurant identifiers, owner identifiers,
    and ratings.

    The restaurant service generates the restaurant identifier,
    assigns the owner, initializes the rating, and persists
    the new record.
    """

    # Obtain the restaurant owner identifier from authenticated
    # user information rather than client-supplied data.
    return create_restaurant(
        restaurant_data,
        user["id"],
    )


# ============================================================
# Restaurant Updates
# ============================================================

@router.patch(
    "/restaurants/{restaurant_id}",
    response_model=Restaurant,
    status_code=status.HTTP_200_OK,
    summary="Update a restaurant",
    description=(
        "Partially update a restaurant's name, cuisine, or address. "
        "Only fields supplied in the request are modified."
    ),
)
def edit_restaurant(
    restaurant_id: int,
    update_data: RestaurantUpdate,
    user: dict = Depends(require_role(RESTAURANT_OWNER)),
):
    """
    Update the editable properties of an existing restaurant.

    Args:
        restaurant_id: Identifier of the restaurant being updated.
        update_data: Validated partial restaurant update.
        user: Authenticated restaurant owner's account information.

    Returns:
        A Restaurant model representing the updated restaurant.

    HTTP Responses:
        200: The restaurant was successfully updated.
        401: Authentication credentials are missing or invalid.
        403: The user lacks the required role or ownership,
            or the associated account is inactive.
        404: The requested restaurant does not exist.
        422: The request failed schema validation.

    Authentication dependencies restrict access to users
    with the restaurant owner role.

    The restaurant service additionally verifies ownership
    of the requested restaurant before applying changes.

    RestaurantUpdate restricts modifications to the restaurant's
    name, cuisine, and address. Omitted properties retain their
    existing values.
    """

    # Pass the authenticated owner's identifier to the service
    # so restaurant ownership can be verified before modification.
    return update_restaurant(
        restaurant_id,
        user["id"],
        update_data,
    )
