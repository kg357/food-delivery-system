
"""
Tests for the restaurant service layer.

These tests verify:
    - Retrieval of restaurant records as validated models.
    - Filtering restaurants by cuisine and rating.
    - Combined restaurant filtering.
    - Restaurant creation and persistence.
    - Unique restaurant identifier allocation.
    - Preservation of existing restaurant records.
    - Restaurant ownership verification.
    - Partial and multiple-field restaurant updates.
    - Rejection of unauthorized and nonexistent updates.
    - Prevention of persistence after rejected operations.

Retrieval and filtering tests use controlled repository
responses.

Creation, ownership, and modification tests use actual
repository functions with isolated temporary JSON storage.

Service functions are invoked directly without submitting
HTTP requests through FastAPI.
"""


import json

import pytest
from fastapi import HTTPException

import app.services.restaurant_service as restaurant_service
from app.repositories.restaurant_repository import load_restaurants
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
    verify_restaurant_ownership,
)


# ============================================================
# Test Constants
# ============================================================

OWNER_ID = "owner1"
OTHER_OWNER_ID = "owner2"
RESTAURANT_ID = 1
MISSING_RESTAURANT_ID = 999


# ============================================================
# Test Fixtures
# ============================================================

@pytest.fixture
def restaurant_creation_file(tmp_path):
    """
    Provide temporary storage containing one restaurant.

    Creation tests use this fixture to verify identifier
    allocation, persistence, and preservation of existing
    restaurant records.
    """

    path = tmp_path / "restaurants.json"

    initial_data = [
        {
            "id": 1,
            "owner_id": "owner_001",
            "name": "Existing Restaurant",
            "cuisine": "Italian",
            "rating": 4.5,
            "address": "100 Main Street",
        },
    ]

    path.write_text(
        json.dumps(initial_data),
        encoding="utf-8",
    )

    return path


@pytest.fixture
def mock_restaurant_data(monkeypatch, restaurant_data):
    """
    Redirect restaurant retrieval to the shared sample records.

    The service's repository reference is temporarily
    replaced so filtering behaviour can be verified
    independently of persistent storage.
    """

    monkeypatch.setattr(
        restaurant_service,
        "load_restaurants",
        lambda: restaurant_data,
    )

    return restaurant_data


# ============================================================
# Restaurant Collection Retrieval
# ============================================================

def test_get_all_restaurants_returns_restaurant_objects(
    mock_restaurant_data,
):
    """
    Verify that the service converts stored restaurant
    dictionaries into validated Restaurant models.
    """

    restaurants = get_all_restaurants()

    assert len(restaurants) == 3
    assert restaurants[0].name == "Restaurant One"

    assert all(
        isinstance(restaurant, Restaurant)
        for restaurant in restaurants
    )


# ============================================================
# Individual Restaurant Retrieval
# ============================================================

def test_service_gets_restaurant_by_id(
    monkeypatch,
    restaurant_data,
):
    """
    Verify that the service retrieves a specific restaurant.

    Repository lookup is replaced with a controlled search
    through the shared sample records.
    """

    def isolated_load_by_id(restaurant_id):
        return next(
            (
                restaurant
                for restaurant in restaurant_data
                if restaurant["id"] == restaurant_id
            ),
            None,
        )

    monkeypatch.setattr(
        restaurant_service,
        "load_restaurant_by_id",
        isolated_load_by_id,
    )

    restaurant = get_restaurant_by_id(2)

    assert isinstance(restaurant, Restaurant)
    assert restaurant.id == 2
    assert restaurant.name == "Restaurant Two"


def test_service_unknown_restaurant_returns_404(monkeypatch):
    """
    Verify that missing restaurant records produce HTTP 404.

    The repository is configured to return None, representing
    a restaurant identifier that does not exist.
    """

    monkeypatch.setattr(
        restaurant_service,
        "load_restaurant_by_id",
        lambda restaurant_id: None,
    )

    with pytest.raises(HTTPException) as error:
        get_restaurant_by_id(MISSING_RESTAURANT_ID)

    assert error.value.status_code == 404
    assert error.value.detail == "Restaurant not found"


# ============================================================
# Restaurant Filtering
# ============================================================

@pytest.mark.parametrize(
    "cuisine",
    [
        "Italian",
        "italian",
        "ITALIAN",
    ],
)
def test_service_filters_restaurants_by_cuisine(
    mock_restaurant_data,
    cuisine,
):
    """
    Verify that cuisine filtering is case-insensitive.

    Different capitalization of the same cuisine should
    produce the same matching restaurant collection.
    """

    restaurants = get_all_restaurants(
        cuisine=cuisine,
    )

    assert len(restaurants) == 1
    assert restaurants[0].name == "Restaurant One"
    assert restaurants[0].cuisine == "Italian"


def test_service_filters_restaurants_by_minimum_rating(
    mock_restaurant_data,
):
    """
    Verify that minimum rating filtering is inclusive.

    Restaurants with ratings equal to the supplied
    threshold should remain in the returned collection.
    """

    restaurants = get_all_restaurants(
        min_rating=4.5,
    )

    assert len(restaurants) == 1
    assert restaurants[0].name == "Restaurant One"


def test_service_combines_cuisine_and_rating_filters(
    mock_restaurant_data,
):
    """
    Verify that restaurants must satisfy both supplied filters.

    Additional sample records ensure that the result would
    differ if either cuisine or rating filtering were ignored.
    """

    mock_restaurant_data.extend([
        {
            **mock_restaurant_data[0],
            "id": 4,
            "name": "Low Rated Italian Restaurant",
            "rating": 3.0,
        },
        {
            **mock_restaurant_data[1],
            "id": 5,
            "name": "Highly Rated Japanese Restaurant",
            "rating": 4.8,
        },
    ])

    restaurants = get_all_restaurants(
        cuisine="Italian",
        min_rating=4.5,
    )

    # The low-rated Italian restaurant must be excluded
    # by the rating filter.
    #
    # The highly rated Japanese restaurant must be excluded
    # by the cuisine filter.
    assert len(restaurants) == 1
    assert restaurants[0].name == "Restaurant One"


def test_service_returns_empty_list_for_no_matches(
    mock_restaurant_data,
):
    """
    Verify that unmatched filtering criteria return an empty list.

    A valid search with no matching records should not
    produce a missing-resource exception.
    """

    restaurants = get_all_restaurants(
        cuisine="Mexican",
    )

    assert restaurants == []


# ============================================================
# Restaurant Creation
# ============================================================

def test_create_restaurant(restaurant_creation_file):
    """
    Verify restaurant creation and persistence.

    The newly created restaurant should receive an unused
    identifier, its specified owner, and an initial rating
    of zero.

    Existing restaurant records must remain unchanged.
    """

    original = load_restaurants(
        restaurant_creation_file
    )

    restaurant_data = RestaurantCreate(
        name="New Cafe",
        cuisine="American",
        address="200 Main Street",
    )

    restaurant = create_restaurant(
        restaurant_data,
        owner_id="owner_002",
        path=restaurant_creation_file,
    )

    # Verify the newly created restaurant model.
    assert isinstance(restaurant, Restaurant)
    assert restaurant.id == 2
    assert restaurant.owner_id == "owner_002"
    assert restaurant.name == "New Cafe"
    assert restaurant.cuisine == "American"
    assert restaurant.address == "200 Main Street"
    assert restaurant.rating == 0.0

    saved_restaurants = load_restaurants(
        restaurant_creation_file
    )

    # Verify persistence and preservation of existing records.
    assert len(saved_restaurants) == 2
    assert saved_restaurants[0] == original[0]

    assert saved_restaurants[1] == restaurant.model_dump()


def test_create_first_restaurant(tmp_path):
    """
    Verify that restaurant creation supports an empty collection.

    The first restaurant should receive identifier 1
    and become the only record in persistent storage.
    """

    path = tmp_path / "restaurants.json"

    path.write_text(
        "[]",
        encoding="utf-8",
    )

    restaurant = create_restaurant(
        RestaurantCreate(
            name="First Cafe",
            cuisine="Canadian",
            address="100 Main Street",
        ),
        owner_id=OWNER_ID,
        path=path,
    )

    assert restaurant.id == 1
    assert restaurant.rating == 0.0

    assert load_restaurants(path) == [
        restaurant.model_dump()
    ]


# ============================================================
# Restaurant Ownership Verification
# ============================================================

def test_owner_can_access_own_restaurant(restaurants_file):
    """
    Verify that restaurant ownership checks accept
    the matching owner identifier.
    """

    restaurant = verify_restaurant_ownership(
        restaurant_id=RESTAURANT_ID,
        owner_id=OWNER_ID,
        path=restaurants_file,
    )

    assert isinstance(restaurant, Restaurant)
    assert restaurant.id == RESTAURANT_ID
    assert restaurant.owner_id == OWNER_ID


def test_owner_cannot_access_another_restaurant(
    restaurants_file,
):
    """
    Verify that restaurant ownership checks reject
    mismatched owner identifiers.
    """

    with pytest.raises(HTTPException) as error:
        verify_restaurant_ownership(
            restaurant_id=RESTAURANT_ID,
            owner_id=OTHER_OWNER_ID,
            path=restaurants_file,
        )

    assert error.value.status_code == 403


def test_nonexistent_restaurant_returns_404(
    restaurants_file,
):
    """
    Verify that ownership verification rejects
    nonexistent restaurant identifiers.
    """

    with pytest.raises(HTTPException) as error:
        verify_restaurant_ownership(
            restaurant_id=MISSING_RESTAURANT_ID,
            owner_id=OWNER_ID,
            path=restaurants_file,
        )

    assert error.value.status_code == 404


# ============================================================
# Restaurant Updates
# ============================================================

@pytest.mark.parametrize(
    "changes",
    [
        {"name": "Updated Cafe"},
        {"address": "200 Main Street"},
    ],
    ids=[
        "name",
        "address",
    ],
)
def test_partial_update_preserves_other_fields(
    restaurants_file,
    changes,
):
    """
    Verify that partial updates modify only supplied properties.

    The returned Restaurant model and persistent storage
    must contain the requested changes.

    Omitted properties and unrelated restaurant records
    must remain unchanged.
    """

    original = load_restaurants(
        restaurants_file
    )

    updated = update_restaurant(
        restaurant_id=RESTAURANT_ID,
        owner_id=OWNER_ID,
        update_data=RestaurantUpdate(**changes),
        path=restaurants_file,
    )

    expected = {
        **original[0],
        **changes,
    }

    assert updated.model_dump() == expected

    saved = load_restaurants(
        restaurants_file
    )

    assert saved[0] == expected

    # All restaurants other than the updated restaurant
    # must retain their original records.
    assert saved[1:] == original[1:]


def test_update_multiple_fields(restaurants_file):
    """
    Verify that multiple restaurant properties can be
    updated within a single operation.

    The returned model and persistent storage must reflect
    all requested modifications.
    """

    original = load_restaurants(
        restaurants_file
    )

    changes = {
        "name": "New Restaurant",
        "cuisine": "Japanese",
        "address": "500 Updated Avenue",
    }

    updated = update_restaurant(
        restaurant_id=RESTAURANT_ID,
        owner_id=OWNER_ID,
        update_data=RestaurantUpdate(**changes),
        path=restaurants_file,
    )

    expected = {
        **original[0],
        **changes,
    }

    assert updated.model_dump() == expected

    saved = load_restaurants(
        restaurants_file
    )

    assert saved[0] == expected
    assert saved[1:] == original[1:]


def test_empty_update_changes_nothing(restaurants_file):
    """
    Verify that empty updates preserve restaurant information.

    An empty RestaurantUpdate model contains no explicitly
    requested modifications.
    """

    original = load_restaurants(
        restaurants_file
    )

    updated = update_restaurant(
        restaurant_id=RESTAURANT_ID,
        owner_id=OWNER_ID,
        update_data=RestaurantUpdate(),
        path=restaurants_file,
    )

    assert updated.model_dump() == original[0]

    assert load_restaurants(
        restaurants_file
    ) == original


# ============================================================
# Restaurant Update Authorization
# ============================================================

def test_non_owner_cannot_update(restaurants_file):
    """
    Verify that restaurant owners cannot modify restaurants
    belonging to other owners.

    Unauthorized updates must produce HTTP 403 and preserve
    the complete original restaurant collection.
    """

    original = load_restaurants(
        restaurants_file
    )

    with pytest.raises(HTTPException) as error:
        update_restaurant(
            restaurant_id=RESTAURANT_ID,
            owner_id=OTHER_OWNER_ID,
            update_data=RestaurantUpdate(
                name="Stolen Cafe",
            ),
            path=restaurants_file,
        )

    assert error.value.status_code == 403

    assert load_restaurants(
        restaurants_file
    ) == original


def test_update_nonexistent_restaurant(restaurants_file):
    """
    Verify that updating a missing restaurant produces 404.

    An update must not create a restaurant when the
    requested identifier does not exist.
    """

    original = load_restaurants(
        restaurants_file
    )

    with pytest.raises(HTTPException) as error:
        update_restaurant(
            restaurant_id=MISSING_RESTAURANT_ID,
            owner_id=OWNER_ID,
            update_data=RestaurantUpdate(
                name="New Name",
            ),
            path=restaurants_file,
        )

    assert error.value.status_code == 404

    assert load_restaurants(
        restaurants_file
    ) == original


# ============================================================
# Rejected Update Persistence
# ============================================================

@pytest.mark.parametrize(
    ("restaurant_id", "owner_id", "expected_status"),
    [
        (RESTAURANT_ID, OTHER_OWNER_ID, 403),
        (MISSING_RESTAURANT_ID, OWNER_ID, 404),
    ],
    ids=[
        "unauthorized-restaurant",
        "missing-restaurant",
    ],
)
def test_rejected_update_does_not_save(
    restaurants_file,
    monkeypatch,
    restaurant_id,
    owner_id,
    expected_status,
):
    """
    Verify that rejected updates never invoke persistence.

    Both unauthorized updates and updates to nonexistent
    restaurants must fail before the repository's save
    function is called.
    """

    def fail_if_called(*args, **kwargs):
        pytest.fail(
            "Rejected restaurant update attempted to save data"
        )

    monkeypatch.setattr(
        restaurant_service,
        "save_restaurants",
        fail_if_called,
    )

    with pytest.raises(HTTPException) as error:
        update_restaurant(
            restaurant_id=restaurant_id,
            owner_id=owner_id,
            update_data=RestaurantUpdate(
                name="Invalid Update",
            ),
            path=restaurants_file,
        )

    assert error.value.status_code == expected_status
