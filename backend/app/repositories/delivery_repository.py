
"""
Repository functions for delivery data persistence.

The delivery repository is responsible for:
    - Loading and saving delivery records.
    - Persisting newly created deliveries.
    - Retrieving individual deliveries by ID.
    - Retrieving deliveries associated with an order.
    - Locating active deliveries associated with an order.
    - Updating existing delivery records.
    - Coordinating delivery and associated order updates.

The repository handles data access without performing
business-level validation, authorization, driver eligibility
checks, or HTTP request handling.

Optional storage paths allow tests to use isolated JSON
files without modifying application data.

Order and delivery repositories share storage synchronization
to support coordinated updates across both resources.

Delivery records are persisted through atomic file replacement
to protect existing storage against incomplete writes.
"""


import json

from contextlib import contextmanager
from pathlib import Path

from app.core import config
from app.core.delivery_status import is_active_status
from app.core.exceptions import (
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.core.persistence import (
    atomic_write_json,
    storage_transaction,
)
from app.repositories.order_repository import (
    update_order,
)



# ============================================================
# Delivery Storage Concurrency
# ============================================================

@contextmanager
def delivery_transaction():
    """
    Protect a sequence of delivery storage operations.

    Delivery operations share storage synchronization
    with order repository operations.

    This allows services to coordinate changes to both
    orders and deliveries without acquiring independent
    repository locks.

    Nested operations are supported through the shared
    reentrant storage lock.

    This context manager provides synchronization within
    the current application process, but does not provide
    automatic rollback or cross-process locking.
    """

    with storage_transaction():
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

    Atomic file replacement protects existing delivery
    records against incomplete serialization or writing.

    The caller is responsible for ensuring that records
    contain valid, JSON-serializable delivery information.
    """

    file_path = _resolve(path)

    atomic_write_json(
        file_path,
        deliveries,
    )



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


# ============================================================
# Coordinated Order and Delivery Updates
# ============================================================

def update_delivery_and_order(
    delivery: dict,
    order: dict,
    original_order: dict,
    delivery_path: Path | None = None,
    order_path: Path | None = None,
) -> dict:
    """
    Persist coordinated delivery and order updates.

    Args:
        delivery: Complete updated delivery record.
        order: Complete updated associated order record.
        original_order: Order record before modification,
            used for recovery if delivery persistence fails.
        delivery_path: Optional alternative delivery
            storage path.
        order_path: Optional alternative order storage path.

    Returns:
        The updated delivery dictionary.

    Raises:
        ResourceNotFoundError: If the associated order or
            delivery does not exist.
        ValueError: If the supplied records do not describe
            the same associated order.
        RuntimeError: If restoring the original order fails.

    The caller must validate the proposed records and hold
    the shared storage lock from the initial resource
    retrieval through completion of this operation.

    Both updates are protected by the shared storage lock.

    If order persistence succeeds but delivery persistence
    fails, the original order is restored before the
    operation releases the lock.

    Recovery is best-effort and cannot protect against
    application termination or filesystem failure between
    writes to separate storage files.
    """

    # Prevent unrelated order records from being modified
    # through a coordinated delivery update.
    if (
        delivery["order_id"] != order["id"]
        or order["id"] != original_order["id"]
    ):
        raise ValueError(
            "Delivery and order associations do not match"
        )

    with delivery_transaction():

        # Preserve the repository's configured default
        # path unless an alternative path is supplied.
        def persist_order(record):
            if order_path is None:
                return update_order(record)

            return update_order(
                record,
                path=order_path,
            )

        # Persist the updated order before attempting
        # to persist its associated delivery.
        updated_order = persist_order(order)

        if updated_order is None:
            raise ResourceNotFoundError(
                "Order not found"
            )

        try:

            updated_delivery = update_delivery(
                delivery,
                path=delivery_path,
            )

            if updated_delivery is None:
                raise ResourceNotFoundError(
                    "Delivery not found"
                )

        except Exception:

            # Restore the original order if the delivery
            # update could not be completed.
            try:

                restored_order = persist_order(
                    original_order
                )

                if restored_order is None:
                    raise RuntimeError(
                        "Original order could not be restored"
                    )

            except Exception as recovery_error:
                raise RuntimeError(
                    "Delivery update failed and order "
                    "recovery was unsuccessful"
                ) from recovery_error

            # Recovery succeeded. Propagate the original
            # delivery persistence error to the caller.
            raise

        return updated_delivery
