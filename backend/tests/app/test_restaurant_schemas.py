
"""
Tests for the restaurant Pydantic schemas.

Restaurant schemas define the structure and validation
requirements of restaurant records, creation requests,
and partial update requests.

These tests verify:
    - Restaurant record field types.
    - Required restaurant ownership information.
    - Valid restaurant creation requests.
    - Required creation properties.
    - Rejection of unsupported creation properties.
    - Partial update behaviour.
    - Normalization of update values.
    - Rejection of modifications to protected properties.

Schemas are instantiated directly to verify validation
behaviour independently of HTTP requests, service logic,
and persistent storage.
"""


import pytest
from pydantic import ValidationError

from app.schemas.restaurant import (
    Restaurant,
    RestaurantCreate,
    RestaurantUpdate,
)


# ============================================================
# Restaurant Record Schema
# ============================================================

def test_invalid_restaurant_data_raises_validation_error():
    """
    Verify that restaurant records require a valid integer ID.

    A nonnumeric identifier cannot be converted into the
    integer type required by the Restaurant schema.

    Model construction must raise a ValidationError.
    """

    bad_item = {
        "id": "not-a-number",
        "owner_id": "ownerX",
        "name": "Broken Place",
        "cuisine": "Unknown",
        "rating": 3.0,
        "address": "3 Test Rd",
    }

    with pytest.raises(ValidationError):
        Restaurant(**bad_item)


def test_restaurant_has_owner():
    """
    Verify that a restaurant record retains its owner identifier.

    The owner identifier associates the restaurant with
    the account responsible for managing it.
    """

    restaurant = Restaurant(
        id=1,
        owner_id="owner11",
        name="Wasabi Ramen",
        cuisine="Japanese",
        rating=4.5,
        address="123 Main St",
    )

    assert restaurant.owner_id == "owner11"


def test_restaurant_requires_owner():
    """
    Verify that restaurant records require ownership information.

    Omitting the owner_id property must cause schema
    validation to fail.
    """

    with pytest.raises(ValidationError):
        Restaurant(
            id=1,
            name="Wasabi Ramen",
            cuisine="Japanese",
            rating=4.5,
            address="123 Main St",
        )


# ============================================================
# Restaurant Creation Schema
# ============================================================

def test_restaurant_creation_schema():
    """
    Verify that RestaurantCreate accepts valid request data.

    The creation schema represents properties supplied
    by clients when creating a restaurant.

    Valid values should be retained by the resulting model.
    """

    restaurant = RestaurantCreate(
        name="Test Cafe",
        cuisine="Cafe",
        address="4 Test Ln",
    )

    assert restaurant.name == "Test Cafe"
    assert restaurant.cuisine == "Cafe"
    assert restaurant.address == "4 Test Ln"


def test_restaurant_creation_schema_requires_name():
    """
    Verify that restaurant creation requires a name.

    Omitting the required name property must produce
    a schema validation error.
    """

    with pytest.raises(ValidationError):
        RestaurantCreate(
            cuisine="Cafe",
            address="4 Test Ln",
        )


def test_restaurant_creation_schema_forbids_extra_fields():
    """
    Verify that restaurant creation rejects unsupported properties.

    Arbitrary additional properties must not be accepted
    by the RestaurantCreate schema.
    """

    with pytest.raises(ValidationError):
        RestaurantCreate(
            name="Test Cafe",
            cuisine="Cafe",
            address="4 Test Ln",
            extra_field="not allowed",
        )


# ============================================================
# Restaurant Update Schema
# ============================================================

def test_valid_partial_update():
    """
    Verify that RestaurantUpdate accepts partial information.

    Updating a restaurant does not require the client
    to supply every editable property.

    Extracting explicitly supplied fields should produce
    only the requested modification.
    """

    update = RestaurantUpdate(
        name="Updated Cafe",
    )

    assert update.name == "Updated Cafe"

    assert update.model_dump(
        exclude_unset=True
    ) == {
        "name": "Updated Cafe"
    }


def test_update_strips_whitespace():
    """
    Verify that restaurant update values are normalized.

    Leading and trailing whitespace should be removed
    from the submitted restaurant name.
    """

    update = RestaurantUpdate(
        name="   Updated Cafe   ",
    )

    assert update.name == "Updated Cafe"


def test_update_allows_omitted_fields():
    """
    Verify that an update may contain no requested changes.

    RestaurantUpdate permits all editable properties
    to be omitted.

    Extracting explicitly supplied properties from an
    empty update should produce an empty dictionary.
    """

    update = RestaurantUpdate()

    assert update.model_dump(
        exclude_unset=True
    ) == {}


# ============================================================
# Protected Restaurant Properties
# ============================================================

@pytest.mark.parametrize(
    "protected_field",
    [
        {"id": 999},
        {"owner_id": "another_owner"},
        {"rating": 5.0},
    ],
    ids=[
        "restaurant-id",
        "owner-id",
        "rating",
    ],
)
def test_protected_fields_cannot_be_updated(
    protected_field,
):
    """
    Verify that protected restaurant properties cannot
    be modified through RestaurantUpdate.

    Restaurant identifiers, ownership information, and
    ratings are managed by the application rather than
    through general restaurant update requests.

    Each unsupported property must produce a
    schema validation error.
    """

    with pytest.raises(ValidationError):
        RestaurantUpdate(**protected_field)
