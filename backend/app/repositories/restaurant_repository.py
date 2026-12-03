
"""
Repository functions for restaurant data persistence.

The restaurant repository is responsible for:
    - Loading restaurant records from JSON storage.
    - Saving the complete collection of restaurant records.
    - Retrieving individual restaurants by their identifiers.

The repository handles data access and persistence, while
business-level validation, authorization, and HTTP request
handling belong to the service and route layers.

Optional storage paths allow tests to use isolated JSON
files without modifying the application's development data.
"""


import json
from pathlib import Path

from app.core.config import RESTAURANTS_FILE


# ============================================================
# Restaurant Data Loading and Persistence
# ============================================================

def load_restaurants(path: Path = RESTAURANTS_FILE) -> list[dict]:
    """
    Load all restaurant records from JSON storage.

    Args:
        path: Location of the restaurant JSON file.
            Defaults to the configured restaurants file.

    Returns:
        A list of dictionaries representing stored restaurants.

        An empty JSON array produces an empty list.

    Raises:
        FileNotFoundError: If the storage file does not exist.
        json.JSONDecodeError: If the file contains invalid JSON.
    """

    with path.open(encoding="utf-8") as file:
        return json.load(file)


def save_restaurants(
    restaurants: list[dict],
    path: Path = RESTAURANTS_FILE,
) -> None:
    """
    Persist the complete collection of restaurant records.

    Args:
        restaurants: List of restaurant dictionaries to save.
        path: Destination JSON file.

    This operation replaces the contents of the existing
    storage file with the supplied collection.

    The caller is responsible for validating restaurant
    information before passing it to the repository.
    """

    # Indentation keeps stored records human-readable
    # during development and debugging.
    with path.open("w", encoding="utf-8") as file:
        json.dump(restaurants, file, indent=2)


# ============================================================
# Individual Restaurant Retrieval
# ============================================================

def load_restaurant_by_id(
    restaurant_id: int,
    path: Path = RESTAURANTS_FILE,
) -> dict | None:
    """
    Retrieve an individual restaurant by its unique identifier.

    Args:
        restaurant_id: Identifier of the requested restaurant.
        path: Location of the restaurant JSON file.

    Returns:
        The matching restaurant dictionary if found.
        None if no restaurant has the supplied identifier.

    The repository returns None rather than raising an HTTP
    exception. The service layer determines how missing
    restaurant records should be handled.
    """

    restaurants = load_restaurants(path)

    for restaurant in restaurants:
        if restaurant["id"] == restaurant_id:
            return restaurant

    return None
