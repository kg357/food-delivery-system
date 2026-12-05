
"""
Repository functions for delivery data persistence.

The delivery repository is responsible for:
    - Loading and saving delivery records.
    - Persisting newly created deliveries.
    - Retrieving individual deliveries by ID.
    - Retrieving deliveries associated with an order.
    - Locating active deliveries associated with an order.
    - Updating existing delivery records.

The repository handles data access without performing
business-level validation, authorization, driver eligibility
checks, or HTTP request handling.

Optional storage paths allow tests to use isolated JSON
files without modifying application data.
"""


import json
from contextlib import contextmanager
from pathlib import Path
from threading import RLock

from app.core import config
from app.core.delivery_status import is_active_status
from app.core.exceptions import ResourceConflictError


# ============================================================
# Delivery Storage Concurrency
# ============================================================

# Serialize access to delivery storage within the current
# application process.
#
# A reentrant lock allows repository operations to be called
# safely within larger locked service operations.
_delivery_lock = RLock()


@contextmanager
def delivery_transaction():
    """
    Protect a sequence of delivery storage operations.

    The lock prevents other threads within the current
    application process from accessing delivery storage
    until the protected operation completes.

    This is a synchronization mechanism rather than a
    database transaction. It does not provide rollback
    or synchronization between application processes.
    """

    with _delivery_lock:
        yield


# ============================================================
# Storage Path Resolution
# ============================================================

def _resolve(path: Path | None) -> Path:
    """
    Resolve the storage path used by the repository.

    Resolving the configured path at runtime allows tests
    to temporarily replace the delivery storage location.
    """
    return path if path is not None else config.DELIVERIES_FILE


# ============================================================
# Delivery Data Loading and Persistence
# ============================================================


def load_deliveries(
    path: Path | None = None,
) -> list[dict]:
    """
    Load all delivery records from JSON storage.

    Args:
        path: Optional alternative delivery storage path.

    Returns:
        A list of stored delivery dictionaries.

        An empty list if the storage file does not exist.
    """

    file_path = _resolve(path)

    with delivery_transaction():
        if not file_path.exists():
            return []

        with file_path.open(encoding="utf-8") as file:
            return json.load(file)


def save_deliveries(
    deliveries: list[dict],
    path: Path | None = None,
) -> None:
    """
    Persist the complete collection of delivery records.

    Args:
        deliveries: Delivery dictionaries to persist.
        path: Optional alternative delivery storage path.

    The caller is responsible for ensuring that records
    contain valid, JSON-serializable delivery information.
    """

    file_path = _resolve(path)

    with delivery_transaction():
        with file_path.open("w", encoding="utf-8") as file:
            json.dump(deliveries, file, indent=4)


# ============================================================
# Delivery Creation
# ============================================================


def create_delivery(
    delivery: dict,
    path: Path | None = None,
) -> dict:
    """
    Persist a newly created delivery.

    Args:
        delivery: Dictionary containing delivery information.
        path: Optional alternative delivery storage path.

    Returns:
        The newly persisted delivery dictionary.

    Raises:
        ValueError: If the delivery identifier already exists.
        ResourceConflictError: If the associated order
            already has an active delivery.

    Creation and conflict checks occur within the same
    locked operation to prevent simultaneous requests
    from creating conflicting delivery records.
    """

    with delivery_transaction():
        deliveries = load_deliveries(path)

        # Prevent duplicate delivery identifiers.
        if any(
            existing["id"] == delivery["id"]
            for existing in deliveries
        ):
            raise ValueError("Delivery ID already exists")

        # An order may have historical delivery records,
        # but cannot have multiple active deliveries.
        if is_active_status(delivery["status"]):
            for existing in deliveries:
                if (
                    existing["order_id"] == delivery["order_id"]
                    and is_active_status(existing["status"])
                ):
                    raise ResourceConflictError(
                        "Order already has an active delivery"
                    )

        deliveries.append(delivery)

        save_deliveries(deliveries, path)

        return delivery


# ============================================================
# Individual Delivery Retrieval
# ============================================================

def load_delivery_by_id(
    delivery_id: str,
    path: Path | None = None,
) -> dict | None:
    """
    Retrieve an individual delivery by its unique identifier.

    Args:
        delivery_id: Identifier of the requested delivery.
        path: Optional alternative delivery storage path.

    Returns:
        The matching delivery dictionary if found.
        Otherwise, None.
    """

    for delivery in load_deliveries(path):
        if delivery["id"] == delivery_id:
            return delivery

    return None


# ============================================================
# Order Delivery Retrieval
# ============================================================

def load_deliveries_by_order(
    order_id: str,
    path: Path | None = None,
) -> list[dict]:
    """
    Retrieve all deliveries associated with an order.

    Args:
        order_id: Identifier of the associated order.
        path: Optional alternative delivery storage path.

    Returns:
        All matching delivery records, including active
        and historical deliveries.
    """

    return [
        delivery
        for delivery in load_deliveries(path)
        if delivery["order_id"] == order_id
    ]


def load_active_delivery_by_order(
    order_id: str,
    path: Path | None = None,
) -> dict | None:
    """
    Retrieve an active delivery associated with an order.

    Args:
        order_id: Identifier of the associated order.
        path: Optional alternative delivery storage path.

    Returns:
        An active delivery dictionary if one exists.
        Otherwise, None.

    Delivered and cancelled records are excluded.
    """

    for delivery in load_deliveries_by_order(
        order_id,
        path,
    ):
        if is_active_status(delivery["status"]):
            return delivery

    return None


# ============================================================
# Driver Delivery Retrieval
# ============================================================

def load_deliveries_by_driver(
    driver_id: str,
    path: Path | None = None,
) -> list[dict]:
    """
    Retrieve all deliveries assigned to a specific driver.

    Args:
        driver_id: Identifier of the assigned driver.
        path: Optional alternative delivery storage path.

    Returns:
        All delivery records assigned to the driver.
    """

    return [
        delivery
        for delivery in load_deliveries(path)
        if delivery.get("driver_id") == driver_id
    ]


# ============================================================
# Delivery Updates
# ============================================================


def update_delivery(
    delivery: dict,
    path: Path | None = None,
) -> dict | None:
    """
    Replace an existing delivery record.

    Args:
        delivery: Complete updated delivery dictionary.
        path: Optional alternative delivery storage path.

    Returns:
        The updated delivery dictionary if found.
        Otherwise, None.

    The caller must validate status transitions, driver
    assignments, timestamps, and order associations before
    persisting the updated record.

    Loading, modification, and persistence occur within
    the same locked operation.
    """

    with delivery_transaction():
        deliveries = load_deliveries(path)

        for index, existing in enumerate(deliveries):
            if existing["id"] == delivery["id"]:
                deliveries[index] = delivery

                save_deliveries(deliveries, path)

                return delivery

        return None

