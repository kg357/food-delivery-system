
"""
Business logic for restaurant management.

The restaurant service is responsible for:
    - Retrieving and filtering restaurant records.
    - Retrieving individual restaurants by their identifiers.
    - Creating and persisting new restaurants.
    - Verifying restaurant ownership.
    - Updating existing restaurant information.

The repository layer handles persistent JSON storage, while
the service layer enforces business rules, coordinates data
operations, and handles missing-resource errors.

Restaurant ownership is verified before existing restaurant
records are modified. Authentication of the requesting user
is handled separately by the API layer.

Alternative storage paths are supported by creation, ownership,
and update operations to allow isolated testing.
"""


from pathlib import Path

from fastapi import HTTPException

from app.core.config import RESTAURANTS_FILE
from app.core.identifiers import generate_restaurant_id
from app.repositories.restaurant_repository import (
    load_restaurant_by_id,
    load_restaurants,
    save_restaurants,
)
from app.schemas.restaurant import (
    Restaurant,
    RestaurantCreate,
    RestaurantUpdate,
)


# ============================================================
# Restaurant Collection Retrieval and Filtering
# ============================================================

def get_all_restaurants(
    cuisine: str | None = None,
    min_rating: float | None = None,
) -> list[Restaurant]:
    """
    Retrieve restaurants matching the supplied search filters.

    Args:
        cuisine: Optional cuisine type. Matching is
            case-insensitive.
        min_rating: Optional minimum restaurant rating,
            inclusive of the supplied value.

    Returns:
        A list of Restaurant models matching all supplied
        filters.

        An empty list if no restaurants satisfy the
        requested criteria.

    When no filters are supplied, all stored restaurants
    are returned.

    When multiple filters are supplied, restaurants must
    satisfy every applicable filter.
    """

    restaurants = load_restaurants()

    # Compare cuisine names without considering capitalization
    # so equivalent search terms produce the same results.
    if cuisine:
        restaurants = [
            restaurant
            for restaurant in restaurants
            if restaurant["cuisine"].lower() == cuisine.lower()
        ]

    # Include restaurants meeting or exceeding the minimum
    # rating. An explicit None check ensures that a minimum
    # rating of 0.0 is treated as a valid filter.
    if min_rating is not None:
        restaurants = [
            restaurant
            for restaurant in restaurants
            if restaurant["rating"] >= min_rating
        ]

    # Convert stored dictionaries into validated response models.
    return [
        Restaurant(**restaurant)
        for restaurant in restaurants
    ]


# ============================================================
# Individual Restaurant Retrieval
# ============================================================

def get_restaurant_by_id(restaurant_id: int) -> Restaurant:
    """
    Retrieve an individual restaurant by its unique identifier.

    Args:
        restaurant_id: Identifier of the requested restaurant.

    Returns:
        A Restaurant model representing the requested record.

    Raises:
        HTTPException:
            404 if the requested restaurant does not exist.
    """

    restaurant = load_restaurant_by_id(restaurant_id)

    # Convert a missing repository record into an HTTP
    # missing-resource error.
    if restaurant is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found",
        )

    return Restaurant(**restaurant)


# ============================================================
# Restaurant Creation
# ============================================================

def create_restaurant(
    restaurant_data: RestaurantCreate,
    owner_id: str,
    path: Path = RESTAURANTS_FILE,
) -> Restaurant:
    """
    Create and persist a new restaurant.

    Args:
        restaurant_data: Validated restaurant creation information.
        owner_id: Identifier of the restaurant's owner.
        path: Location of restaurant JSON storage.

    Returns:
        A Restaurant model representing the newly created
        restaurant.

    Newly created restaurants receive:
        - A unique positive integer identifier.
        - The supplied restaurant owner identifier.
        - An initial rating of 0.0.

    The caller is responsible for authenticating the restaurant
    owner and verifying their permission to create restaurants.
    """

    # Load existing records so they are preserved when the
    # newly created restaurant is added to storage.
    raw_data = load_restaurants(path)

    # Assign the smallest unused positive restaurant identifier.
    new_id = generate_restaurant_id(raw_data)

    # Server-managed properties are assigned independently
    # of the client-supplied restaurant information.
    new_restaurant = Restaurant(
        id=new_id,
        owner_id=owner_id,
        name=restaurant_data.name,
        cuisine=restaurant_data.cuisine,
        rating=0.0,
        address=restaurant_data.address,
    )

    # Convert the validated model into a dictionary suitable
    # for persistent JSON storage.
    raw_data.append(new_restaurant.model_dump())

    save_restaurants(raw_data, path)

    return new_restaurant


# ============================================================
# Restaurant Ownership Verification
# ============================================================

def verify_restaurant_ownership(
    restaurant_id: int,
    owner_id: str,
    path: Path = RESTAURANTS_FILE,
) -> Restaurant:
    """
    Verify that a restaurant belongs to the supplied owner.

    Args:
        restaurant_id: Identifier of the requested restaurant.
        owner_id: Expected identifier of the restaurant owner.
        path: Location of restaurant JSON storage.

    Returns:
        A Restaurant model representing the restaurant
        when ownership is verified successfully.

    Raises:
        HTTPException:
            403 if the restaurant belongs to another owner.
            404 if the requested restaurant does not exist.

    This operation verifies the relationship between a stored
    restaurant record and a supplied owner identifier.

    It does not authenticate the requesting user or independently
    verify that the supplied owner identifier belongs to them.
    """

    restaurants = load_restaurants(path)

    for restaurant in restaurants:
        if restaurant["id"] == restaurant_id:

            # Reject modifications requested using an owner
            # identifier that does not match the stored record.
            if restaurant["owner_id"] != owner_id:
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "You do not have permission to modify "
                        "this restaurant."
                    ),
                )

            return Restaurant(**restaurant)

    raise HTTPException(
        status_code=404,
        detail="Restaurant not found.",
    )


# ============================================================
# Restaurant Updates
# ============================================================

def update_restaurant(
    restaurant_id: int,
    owner_id: str,
    update_data: RestaurantUpdate,
    path: Path = RESTAURANTS_FILE,
) -> Restaurant:
    """
    Update the editable properties of an existing restaurant.

    Args:
        restaurant_id: Identifier of the restaurant to update.
        owner_id: Expected identifier of the restaurant owner.
        update_data: Validated partial restaurant update.
        path: Location of restaurant JSON storage.

    Returns:
        A Restaurant model representing the updated restaurant.

    Raises:
        HTTPException:
            403 if the supplied owner identifier does not
                match the restaurant's stored owner identifier.
            404 if the requested restaurant does not exist.

    Only properties explicitly supplied through the update
    model are modified. Omitted properties retain their
    existing values.

    Protected properties, including restaurant identifiers,
    owner identifiers, and ratings, are excluded from the
    restaurant update schema.
    """

    # Verify restaurant existence and ownership before
    # modifying any persistent restaurant information.
    verify_restaurant_ownership(
        restaurant_id,
        owner_id,
        path,
    )

    restaurants = load_restaurants(path)

    # Include only fields explicitly supplied by the client,
    # preserving existing values for omitted properties.
    changes = update_data.model_dump(exclude_unset=True)

    for restaurant in restaurants:
        if restaurant["id"] == restaurant_id:

            # Apply the requested changes without replacing
            # unrelated restaurant properties.
            restaurant.update(changes)

            # Validate the complete updated record before
            # persisting the modified restaurant collection.
            updated_restaurant = Restaurant(**restaurant)

            save_restaurants(restaurants, path)

            return updated_restaurant

    # Defensive fallback if the requested restaurant is
    # removed between ownership verification and retrieval.
    raise HTTPException(
        status_code=404,
        detail="Restaurant not found.",
    )
