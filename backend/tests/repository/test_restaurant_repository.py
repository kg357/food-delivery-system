
"""
Tests for the restaurant repository layer.

The restaurant repository is responsible for loading,
saving, and retrieving restaurant records from JSON storage.

These tests verify:
    - Loading restaurant records from persistent storage.
    - Handling empty restaurant collections.
    - Retrieving individual restaurants by their identifiers.
    - Handling unknown restaurant identifiers.
    - Creating restaurant storage files.
    - Persisting complete restaurant collections.
    - Replacing previously stored restaurant records.

All tests use temporary JSON files to avoid modifying
the application's development restaurant data.

Restaurant business rules, schema validation, and ownership
verification are tested separately in the service and
API route test suites.
"""


import json

from app.repositories.restaurant_repository import (
    load_restaurant_by_id,
    load_restaurants,
    save_restaurants,
)


# ============================================================
# Restaurant Data Loading
# ============================================================

def test_load_restaurants_reads_isolated_test_data(tmp_path):
    """
    Verify that restaurant records can be loaded from JSON.

    A temporary storage file is initialized with two sample
    restaurants.

    The repository should return a list containing two
    records, with the expected restaurant appearing first.
    """

    test_data = [
        {
            "id": 1,
            "owner_id": "owner01",
            "name": "Test Diner",
            "cuisine": "American",
            "rating": 4.0,
            "address": "1 Test St",
        },
        {
            "id": 2,
            "owner_id": "owner02",
            "name": "Test Bistro",
            "cuisine": "French",
            "rating": 4.8,
            "address": "2 Test Ave",
        },
    ]

    test_file = tmp_path / "restaurants.json"

    # Establish existing restaurant records independently
    # of the repository's saving function.
    test_file.write_text(
        json.dumps(test_data),
        encoding="utf-8",
    )

    data = load_restaurants(path=test_file)

    assert isinstance(data, list)
    assert len(data) == 2
    assert data[0]["name"] == "Test Diner"


def test_load_restaurants_returns_empty_list(tmp_path):
    """
    Verify that an empty JSON collection returns an empty list.

    A storage file containing a valid, empty JSON array
    represents a restaurant collection with no records.

    Loading this collection should not produce an error.
    """

    test_file = tmp_path / "restaurants.json"

    test_file.write_text(
        "[]",
        encoding="utf-8",
    )

    restaurants = load_restaurants(path=test_file)

    assert restaurants == []


# ============================================================
# Individual Restaurant Retrieval
# ============================================================

def test_load_restaurant_by_id_finds_existing_restaurant(data_files):
    """
    Verify that an existing restaurant can be retrieved by its ID.

    The shared data_files fixture provides three sample
    restaurants in temporary JSON storage.

    The repository should retrieve the record corresponding
    to the requested identifier rather than another restaurant.
    """

    # Only the temporary restaurant storage file is required.
    restaurants_file, _ = data_files

    restaurant = load_restaurant_by_id(
        restaurant_id=2,
        path=restaurants_file,
    )

    assert restaurant is not None
    assert restaurant["id"] == 2
    assert restaurant["name"] == "Restaurant Two"


def test_load_restaurant_by_id_returns_none_for_unknown_id(data_files):
    """
    Verify that an unknown restaurant identifier returns None.

    The requested identifier does not correspond to any
    restaurant in the shared sample data.

    The repository returns None rather than raising an HTTP
    exception, allowing the service layer to determine how
    the missing resource should be handled.
    """

    restaurants_file, _ = data_files

    restaurant = load_restaurant_by_id(
        restaurant_id=999,
        path=restaurants_file,
    )

    assert restaurant is None


# ============================================================
# Restaurant Data Persistence
# ============================================================

def test_save_restaurants_writes_json_file(
    tmp_path,
    restaurant_data,
):
    """
    Verify that restaurant records can be persisted to JSON.

    The shared restaurant_data fixture supplies sample
    restaurant records.

    The repository should create the destination file
    and write the complete supplied collection.

    Reading the resulting JSON directly verifies that
    persistent storage contains the expected records.
    """

    test_file = tmp_path / "restaurants.json"

    save_restaurants(
        restaurants=restaurant_data,
        path=test_file,
    )

    # Confirm that the destination storage file was created.
    assert test_file.exists()

    # Read the JSON directly to verify persistence
    # independently of the repository's loading function.
    with test_file.open(encoding="utf-8") as file:
        saved_data = json.load(file)

    assert saved_data == restaurant_data


def test_save_restaurants_overwrites_existing_data(
    tmp_path,
    restaurant_data,
):
    """
    Verify that saving a restaurant collection replaces old data.

    Temporary storage is initialized with an existing
    restaurant record that is not part of the new collection.

    Saving the new collection should replace the previous
    contents rather than append the new records.

    The resulting collection should match the supplied
    records and exclude the previously stored restaurant.
    """

    test_file = tmp_path / "restaurants.json"

    # Establish an existing record that should be removed
    # when the complete restaurant collection is replaced.
    test_file.write_text(
        json.dumps([
            {
                "id": 999,
                "name": "Old Restaurant",
            },
        ]),
        encoding="utf-8",
    )

    save_restaurants(
        restaurants=restaurant_data,
        path=test_file,
    )

    saved_data = load_restaurants(path=test_file)

    # Verify that the complete stored collection matches
    # the newly supplied restaurant records.
    assert saved_data == restaurant_data

    # Confirm that the previous record was not retained.
    assert all(item["id"] != 999 for item in saved_data)
