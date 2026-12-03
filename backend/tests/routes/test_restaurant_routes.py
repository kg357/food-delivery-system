
"""
Tests for the restaurant API routes.

These tests verify:
    - Retrieving restaurant collections.
    - Filtering restaurants by cuisine and rating.
    - Retrieving individual restaurants.
    - Creating restaurants using valid request data.
    - Updating existing restaurant information.
    - Rejecting invalid creation and update requests.
    - Correct communication between routes and services.
    - Enforcing restaurant-specific authentication and
      authorization requirements.

Restaurant operations are tested using isolated sample data
and mocked service functions where appropriate.

Authentication is simulated for general restaurant operations
and performed using genuine access tokens for tests concerning
authentication and role-based authorization.
"""


import pytest

import app.services.restaurant_service as restaurant_service
from app.api.routes import restaurants as restaurant_routes
from app.schemas.restaurant import (
    Restaurant,
    RestaurantCreate,
    RestaurantUpdate,
)


# ============================================================
# Test Fixtures
# ============================================================


@pytest.fixture
def restaurant_routes_client(
    api_client,
    override_user,
    monkeypatch,
    restaurant_data,
):
    """
    Provide a client using isolated restaurant data
    and simulated restaurant owner authentication.

    Repository loading functions are redirected to the
    shared sample restaurant records.

    Authentication is overridden to test restaurant
    operations independently of token validation.
    """

    def isolated_load_by_id(restaurant_id):
        """
        Retrieve a restaurant from the shared sample data.
        """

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
        "load_restaurants",
        lambda: restaurant_data,
    )

    monkeypatch.setattr(
        restaurant_service,
        "load_restaurant_by_id",
        isolated_load_by_id,
    )

    override_user(
        user_id="development_owner",
        role="restaurant_owner",
    )

    return api_client




@pytest.fixture
def authenticated_restaurant_client(
    authenticated_api_client,
):
    """
    Provide a restaurant test client using genuine
    authentication and isolated account storage.
    """

    return authenticated_api_client



# ============================================================
# Restaurant Collection Retrieval
# ============================================================

def test_restaurants_endpoint_returns_correct_data(
    restaurant_routes_client,
):
    """
    Verify that the restaurant listing endpoint returns
    the expected collection.

    The shared test data contains three restaurants.

    The endpoint must return HTTP 200 and the expected
    restaurant data.
    """

    response = restaurant_routes_client.get("/restaurants")

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 3
    assert data[0]["name"] == "Restaurant One"


# ============================================================
# Restaurant Filtering
# ============================================================

def test_filter_restaurants_by_cuisine(
    restaurant_routes_client,
):
    """
    Verify that restaurant collections can be filtered by cuisine.

    Only restaurants matching the supplied cuisine should
    be included in the response.
    """

    response = restaurant_routes_client.get(
        "/restaurants",
        params={"cuisine": "Italian"},
    )

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["name"] == "Restaurant One"


def test_filter_restaurants_by_min_rating(
    restaurant_routes_client,
):
    """
    Verify that restaurants can be filtered by minimum rating.

    Only restaurants meeting or exceeding the supplied
    minimum rating should be returned.
    """

    response = restaurant_routes_client.get(
        "/restaurants",
        params={"min_rating": 4.5},
    )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["name"] == "Restaurant One"


def test_filter_returns_empty_list(
    restaurant_routes_client,
):
    """
    Verify that a filter with no matching restaurants
    returns an empty collection.

    An empty search result is valid and should produce
    HTTP 200 rather than HTTP 404.
    """

    response = restaurant_routes_client.get(
        "/restaurants",
        params={"cuisine": "Mexican"},
    )

    assert response.status_code == 200
    assert response.json() == []


# ============================================================
# Individual Restaurant Retrieval
# ============================================================

def test_get_restaurant_by_id(
    restaurant_routes_client,
):
    """
    Verify that an existing restaurant can be retrieved by ID.

    The endpoint should return HTTP 200 and the restaurant
    associated with the supplied identifier.
    """

    response = restaurant_routes_client.get("/restaurants/1")

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == 1
    assert data["name"] == "Restaurant One"


def test_get_second_restaurant(
    restaurant_routes_client,
):
    """
    Verify that retrieval works for another valid identifier.

    This guards against implementations that incorrectly
    return the first stored restaurant regardless of ID.
    """

    response = restaurant_routes_client.get("/restaurants/2")

    assert response.status_code == 200

    data = response.json()

    assert data["name"] == "Restaurant Two"


def test_get_invalid_restaurant_returns_404(
    restaurant_routes_client,
):
    """
    Verify that requesting an unknown restaurant returns
    HTTP 404 and a descriptive error message.
    """

    response = restaurant_routes_client.get("/restaurants/999")

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Restaurant not found"
    }


# ============================================================
# Restaurant Creation
# ============================================================

def test_create_restaurant_returns_201(
    monkeypatch,
    restaurant_routes_client,
):
    """
    Verify that a valid creation request returns HTTP 201.

    The service is replaced with a mock so the route's
    request handling and response structure can be tested
    without modifying persistent restaurant data.
    """

    def mock_create_restaurant(restaurant_data, owner_id):
        # Verify that the route forwards a validated model.
        assert isinstance(restaurant_data, RestaurantCreate)

        # The identifier must match the owner simulated
        # by the authentication fixture.
        assert owner_id == "development_owner"

        return Restaurant(
            id=4,
            owner_id=owner_id,
            name=restaurant_data.name,
            cuisine=restaurant_data.cuisine,
            rating=0.0,
            address=restaurant_data.address,
        )

    monkeypatch.setattr(
        restaurant_routes,
        "create_restaurant",
        mock_create_restaurant,
    )

    response = restaurant_routes_client.post(
        "/restaurants",
        json={
            "name": "New Cafe",
            "cuisine": "Canadian",
            "address": "100 Main Street",
        },
    )

    assert response.status_code == 201
    assert response.json()["name"] == "New Cafe"
    assert response.json()["owner_id"] == "development_owner"
    assert response.json()["rating"] == 0.0


def test_create_restaurant_passes_correct_data(
    monkeypatch,
    restaurant_routes_client,
):
    """
    Verify that the creation route forwards the expected
    information to the restaurant service.

    A mock service records the validated request properties
    and authenticated owner identifier.
    """

    received = {}

    def mock_create_restaurant(restaurant_data, owner_id):
        received["name"] = restaurant_data.name
        received["cuisine"] = restaurant_data.cuisine
        received["address"] = restaurant_data.address
        received["owner_id"] = owner_id

        return Restaurant(
            id=4,
            owner_id=owner_id,
            name=restaurant_data.name,
            cuisine=restaurant_data.cuisine,
            rating=0.0,
            address=restaurant_data.address,
        )

    monkeypatch.setattr(
        restaurant_routes,
        "create_restaurant",
        mock_create_restaurant,
    )

    response = restaurant_routes_client.post(
        "/restaurants",
        json={
            "name": "Test Bistro",
            "cuisine": "French",
            "address": "200 Oak Avenue",
        },
    )

    assert response.status_code == 201
    assert received == {
        "name": "Test Bistro",
        "cuisine": "French",
        "address": "200 Oak Avenue",
        "owner_id": "development_owner",
    }


# ============================================================
# Restaurant Creation Validation
# ============================================================

@pytest.mark.parametrize(
    "invalid_data",
    [
        # Missing required name.
        {
            "cuisine": "American",
            "address": "123 Main Street",
        },

        # Empty or whitespace-only name.
        {
            "name": "",
            "cuisine": "American",
            "address": "123 Main Street",
        },
        {
            "name": "   ",
            "cuisine": "American",
            "address": "123 Main Street",
        },

        # Empty required fields.
        {
            "name": "New Cafe",
            "cuisine": "",
            "address": "123 Main Street",
        },
        {
            "name": "New Cafe",
            "cuisine": "American",
            "address": "",
        },

        # Name exceeds the permitted length.
        {
            "name": "A" * 101,
            "cuisine": "American",
            "address": "123 Main Street",
        },

        # Protected server-managed properties.
        {
            "name": "New Cafe",
            "cuisine": "American",
            "address": "123 Main Street",
            "rating": 5.0,
        },
        {
            "name": "New Cafe",
            "cuisine": "American",
            "address": "123 Main Street",
            "owner_id": "fake_owner",
        },

        # Invalid property type.
        {
            "name": 123,
            "cuisine": "American",
            "address": "123 Main Street",
        },
    ],
)
def test_invalid_restaurant_creation(
    invalid_data,
    restaurant_routes_client,
):
    """
    Verify that invalid creation requests return HTTP 422.

    Parametrization tests nine invalid request bodies,
    including missing fields, invalid values, excessive
    field lengths, and protected properties.
    """

    response = restaurant_routes_client.post(
        "/restaurants",
        json=invalid_data,
    )

    assert response.status_code == 422


# ============================================================
# Restaurant Creation Authorization
# ============================================================

def test_owner_creates_a_restaurant_under_their_own_id(
    authenticated_restaurant_client,
    add_account,
    auth_headers,
    monkeypatch,
):
    """
    Verify that restaurant creation uses the authenticated
    owner's identifier.

    Genuine authentication is used to establish the caller's
    identity. The creation service is mocked to verify the
    supplied owner identifier without modifying storage.
    """

    add_account(
        "owner-7",
        role="restaurant_owner",
    )

    seen = {}

    def fake_create(restaurant_data, owner_id):
        seen["owner_id"] = owner_id

        return Restaurant(
            id=9,
            owner_id=owner_id,
            name=restaurant_data.name,
            cuisine=restaurant_data.cuisine,
            rating=0.0,
            address=restaurant_data.address,
        )

    monkeypatch.setattr(
        restaurant_routes,
        "create_restaurant",
        fake_create,
    )

    response = authenticated_restaurant_client.post(
        "/restaurants",
        json={
            "name": "Cafe",
            "cuisine": "Canadian",
            "address": "1 Rd",
        },
        headers=auth_headers(
            "owner-7",
            role="restaurant_owner",
        ),
    )

    assert response.status_code == 201
    assert seen["owner_id"] == "owner-7"


def test_customer_cannot_create_a_restaurant(
    authenticated_restaurant_client,
    add_account,
    auth_headers,
):
    """
    Verify that customer accounts cannot create restaurants.

    Valid authentication credentials do not grant access
    when the associated account lacks the required role.
    """

    add_account("customer-1")

    response = authenticated_restaurant_client.post(
        "/restaurants",
        json={
            "name": "Cafe",
            "cuisine": "Canadian",
            "address": "1 Rd",
        },
        headers=auth_headers("customer-1"),
    )

    assert response.status_code == 403


def test_creating_a_restaurant_without_a_token_returns_401(
    authenticated_restaurant_client,
):
    """
    Verify that unauthenticated users cannot create restaurants.

    A valid request body must not authorize restaurant creation
    without valid authentication credentials.
    """

    response = authenticated_restaurant_client.post(
        "/restaurants",
        json={
            "name": "Cafe",
            "cuisine": "Canadian",
            "address": "1 Rd",
        },
    )

    assert response.status_code == 401


# ============================================================
# Restaurant Updates
# ============================================================

def test_update_restaurant_returns_200(
    monkeypatch,
    restaurant_routes_client,
):
    """
    Verify that a valid update returns the modified restaurant.

    The update service is mocked to verify the supplied
    identifier, owner, and validated request model without
    modifying persistent storage.
    """

    def mock_update_restaurant(
        restaurant_id,
        owner_id,
        update_data,
    ):
        assert restaurant_id == 1
        assert owner_id == "development_owner"
        assert isinstance(update_data, RestaurantUpdate)

        return Restaurant(
            id=1,
            owner_id=owner_id,
            name=update_data.name,
            cuisine="Italian",
            rating=4.5,
            address="100 Main Street",
        )

    monkeypatch.setattr(
        restaurant_routes,
        "update_restaurant",
        mock_update_restaurant,
    )

    response = restaurant_routes_client.patch(
        "/restaurants/1",
        json={"name": "Updated Cafe"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == 1
    assert data["name"] == "Updated Cafe"
    assert data["cuisine"] == "Italian"


def test_update_restaurant_passes_only_requested_fields(
    monkeypatch,
    restaurant_routes_client,
):
    """
    Verify that partial updates preserve which properties
    were explicitly supplied.

    The route must forward an update model that allows the
    service to distinguish omitted properties from requested
    modifications.
    """

    received = {}

    def mock_update_restaurant(
        restaurant_id,
        owner_id,
        update_data,
    ):
        received["restaurant_id"] = restaurant_id
        received["owner_id"] = owner_id

        received["changes"] = update_data.model_dump(
            exclude_unset=True
        )

        return Restaurant(
            id=restaurant_id,
            owner_id=owner_id,
            name="Original Cafe",
            cuisine="Italian",
            rating=4.5,
            address=update_data.address,
        )

    monkeypatch.setattr(
        restaurant_routes,
        "update_restaurant",
        mock_update_restaurant,
    )

    response = restaurant_routes_client.patch(
        "/restaurants/1",
        json={"address": "500 New Street"},
    )

    assert response.status_code == 200

    assert received == {
        "restaurant_id": 1,
        "owner_id": "development_owner",
        "changes": {"address": "500 New Street"},
    }

    assert response.json()["address"] == "500 New Street"


# ============================================================
# Restaurant Update Validation
# ============================================================

@pytest.mark.parametrize(
    "invalid_data",
    [
        # Empty, null, or excessively long names.
        {"name": ""},
        {"name": "   "},
        {"name": None},
        {"name": "A" * 101},

        # Invalid cuisine or address values.
        {"cuisine": ""},
        {"cuisine": None},
        {"address": ""},
        {"address": None},

        # Protected server-managed properties.
        {"rating": 5.0},
        {"owner_id": "fake_owner"},
        {"id": 999},

        # Invalid property type.
        {"name": 123},
    ],
)
def test_invalid_restaurant_update(
    invalid_data,
    restaurant_routes_client,
):
    """
    Verify that invalid update requests return HTTP 422.

    Parametrization tests twelve invalid request bodies,
    including invalid values and attempts to modify
    protected properties.
    """

    response = restaurant_routes_client.patch(
        "/restaurants/1",
        json=invalid_data,
    )

    assert response.status_code == 422


def test_invalid_update_does_not_call_service(
    monkeypatch,
    restaurant_routes_client,
):
    """
    Verify that invalid requests are rejected before the
    restaurant service is invoked.

    The update service is replaced with a function that
    immediately fails the test if called.
    """

    def fail_if_called(*args, **kwargs):
        pytest.fail("Update service should not be called")

    monkeypatch.setattr(
        restaurant_routes,
        "update_restaurant",
        fail_if_called,
    )

    response = restaurant_routes_client.patch(
        "/restaurants/1",
        json={"name": None},
    )

    assert response.status_code == 422


# ============================================================
# Restaurant Update Authorization
# ============================================================

def test_customer_cannot_edit_a_restaurant(
    authenticated_restaurant_client,
    add_account,
    auth_headers,
):
    """
    Verify that customer accounts cannot modify restaurants.

    Restaurant modification requires authentication with
    the restaurant owner role.
    """

    add_account("customer-1")

    response = authenticated_restaurant_client.patch(
        "/restaurants/1",
        json={"name": "Renamed"},
        headers=auth_headers("customer-1"),
    )

    assert response.status_code == 403
