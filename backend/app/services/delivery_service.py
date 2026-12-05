

"""
Business logic for delivery management.

The delivery service is responsible for:
    - Validating delivery creation requests.
    - Verifying staff authorization and restaurant ownership.
    - Determining order eligibility.
    - Preventing duplicate active deliveries.
    - Generating delivery identifiers and timestamps.
    - Creating and persisting delivery records.
    - Retrieving individual delivery records.
    - Validating driver assignment requirements.
    - Assigning and reassigning drivers to deliveries.
    - Retrieving eligible drivers for delivery assignment.

Persistent storage is handled by the repository layer.

The service raises application-level exceptions rather
than constructing HTTP responses, allowing delivery
business logic to remain independent of the API layer.
"""



from datetime import datetime, timezone

from app.core.delivery_status import (
    ASSIGNED,
    DEFAULT_STATUS,
    PENDING,
)
from app.core.exceptions import (
    InvalidOperationError,
    PermissionDeniedError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.core.identifiers import generate_delivery_id
from app.core.order_status import (
    CONFIRMED,
    DEFAULT_STATUS as DEFAULT_ORDER_STATUS,
    PREPARING,
    READY,
)
from app.core.roles import (
    ADMIN,
    DRIVER,
    RESTAURANT_OWNER,
)
from app.repositories.customer_repository import (
    load_customer_by_id,
    load_customers,
)
from app.repositories.delivery_repository import (
    create_delivery as persist_delivery,
    delivery_transaction,
    load_active_delivery_by_order,
    load_delivery_by_id,
    update_delivery,
)
from app.repositories.order_repository import (
    load_order_by_id,
)
from app.repositories.restaurant_repository import (
    load_restaurant_by_id,
)
from app.schemas.delivery import (
    Delivery,
    DriverSummary,
)


# ============================================================
# Delivery Creation Requirements
# ============================================================

# Staff may arrange deliveries after an order has been
# confirmed, including while its items are being prepared.
#
# Dispatching a delivery requires separate validation.
ELIGIBLE_ORDER_STATUSES = (
    CONFIRMED,
    PREPARING,
    READY,
)



# ============================================================
# Driver Assignment Requirements
# ============================================================

# Drivers may be assigned or reassigned before a delivery
# has been dispatched.
#
# Deliveries that are out for delivery, completed, or
# cancelled cannot receive a new driver assignment.
ASSIGNABLE_DELIVERY_STATUSES = (
    PENDING,
    ASSIGNED,
)


# ============================================================
# Staff Authorization
# ============================================================

def require_delivery_staff(user: dict) -> None:
    """
    Verify that a user may manage deliveries.

    Args:
        user: Authenticated account information.

    Raises:
        PermissionDeniedError: If the account is inactive
            or does not have an authorized staff role.

    Restaurant-specific ownership requirements are
    validated separately using the associated order.
    """

    if not user.get("active", False):
        raise PermissionDeniedError(
            "Account is inactive"
        )

    if user.get("role") not in (
        ADMIN,
        RESTAURANT_OWNER,
    ):
        raise PermissionDeniedError(
            "You do not have permission to manage deliveries"
        )


def require_order_management_access(
    order: dict,
    user: dict,
) -> None:
    """
    Verify that a staff member may manage an order's delivery.

    Args:
        order: Associated order record.
        user: Authenticated account information.

    Raises:
        PermissionDeniedError: If the user does not have
            an authorized staff role or does not own the
            associated restaurant.

    Administrators may manage deliveries for any restaurant.

    Restaurant owners may manage deliveries only for
    restaurants associated with their account.
    """

    require_delivery_staff(user)

    if user["role"] == ADMIN:
        return

    restaurant = load_restaurant_by_id(
        order["restaurant_id"]
    )

    # Missing restaurant information must not allow
    # ownership verification to be bypassed.
    if (
        restaurant is None
        or restaurant.get("owner_id") != user["id"]
    ):
        raise PermissionDeniedError(
            "You do not have permission to manage "
            "deliveries for this restaurant"
        )


# ============================================================
# Associated Order Retrieval
# ============================================================

def get_delivery_order(order_id: str) -> dict:
    """
    Retrieve the order associated with a delivery.

    Args:
        order_id: Unique identifier of the associated order.

    Returns:
        The requested order dictionary.

    Raises:
        ResourceNotFoundError: If the order does not exist.
    """

    order = load_order_by_id(order_id)

    if order is None:
        raise ResourceNotFoundError("Order not found")

    return order



# ============================================================
# Individual Delivery Retrieval
# ============================================================

def get_delivery(delivery_id: str) -> dict:
    """
    Retrieve an individual delivery by its unique identifier.

    Args:
        delivery_id: Identifier of the requested delivery.

    Returns:
        The requested delivery dictionary.

    Raises:
        ResourceNotFoundError: If the delivery does not exist.

    This function retrieves the delivery without performing
    authorization checks.

    The calling operation must verify that the requesting
    user is authorized to access the associated delivery
    and order.
    """

    delivery = load_delivery_by_id(delivery_id)

    if delivery is None:
        raise ResourceNotFoundError(
            "Delivery not found"
        )

    return delivery


# ============================================================
# Order Eligibility Validation
# ============================================================

def validate_order_eligibility(order: dict) -> None:
    """
    Verify that an order is eligible for delivery creation.

    Args:
        order: Associated order record.

    Raises:
        InvalidOperationError: If the current order status
            does not permit delivery creation.

    Orders created before status tracking was introduced
    are treated as placed orders.
    """

    order_status = order.get(
        "status",
        DEFAULT_ORDER_STATUS,
    )

    if order_status not in ELIGIBLE_ORDER_STATUSES:
        raise InvalidOperationError(
            "Order is not eligible for delivery creation"
        )


# ============================================================
# Active Delivery Validation
# ============================================================

def validate_no_active_delivery(
    order_id: str,
) -> None:
    """
    Verify that an order does not have an active delivery.

    Args:
        order_id: Identifier of the associated order.

    Raises:
        ResourceConflictError: If an active delivery
            already exists for the order.

    Historical cancelled deliveries do not prevent a new
    delivery from being created for an eligible order.
    """

    existing_delivery = load_active_delivery_by_order(
        order_id
    )

    if existing_delivery is not None:
        raise ResourceConflictError(
            "Order already has an active delivery"
        )


# ============================================================
# Delivery Creation
# ============================================================

def create_delivery(
    order_id: str,
    user: dict,
) -> dict:
    """
    Create a delivery for an eligible customer order.

    Args:
        order_id: Identifier of the associated order.
        user: Authenticated staff account information.

    Returns:
        The newly persisted delivery dictionary.

    Raises:
        PermissionDeniedError: If the requesting user
            cannot manage deliveries for the order.
        ResourceNotFoundError: If the order does not exist.
        InvalidOperationError: If the order is ineligible.
        ResourceConflictError: If an active delivery
            already exists.

    Newly created deliveries have a unique identifier,
    a pending status, and no assigned driver.

    Delivery validation and persistence occur within a
    locked operation to prevent concurrent creation
    requests from producing multiple active deliveries
    for the same order.
    """

    # Reject unauthorized accounts before accessing orders.
    require_delivery_staff(user)

    with delivery_transaction():
        order = get_delivery_order(order_id)

        require_order_management_access(
            order,
            user,
        )

        validate_order_eligibility(order)

        validate_no_active_delivery(order_id)

        # Use a single UTC timestamp for both creation
        # and initial modification.
        now = datetime.now(timezone.utc)

        delivery = Delivery(
            id=generate_delivery_id(),
            order_id=order_id,
            driver_id=None,
            status=DEFAULT_STATUS,
            created_at=now,
            updated_at=now,
            delivered_at=None,
        )

        # Convert datetime fields to JSON-compatible
        # strings before persisting the delivery.
        record = delivery.model_dump(
            mode="json"
        )

        return persist_delivery(record)


# ============================================================
# Driver Assignment Validation
# ============================================================

def validate_delivery_assignable(delivery: dict) -> None:
    """
    Verify that a delivery may receive a driver assignment.

    Args:
        delivery: Existing delivery record.

    Raises:
        InvalidOperationError: If the delivery's current
            status does not permit driver assignment.

    Pending deliveries may receive their initial driver
    assignment.

    Assigned deliveries may be reassigned before dispatch.

    Deliveries that have been dispatched, completed, or
    cancelled cannot receive another driver assignment.
    """

    if delivery["status"] not in ASSIGNABLE_DELIVERY_STATUSES:
        raise InvalidOperationError(
            "Delivery is not eligible for driver assignment"
        )


def validate_driver_eligibility(driver_id: str) -> dict:
    """
    Verify that an account is eligible to receive deliveries.

    Args:
        driver_id: Identifier of the proposed driver.

    Returns:
        The eligible driver account dictionary.

    Raises:
        ResourceNotFoundError: If the account does not exist.
        InvalidOperationError: If the account does not have
            the driver role or is inactive.

    Driver accounts are stored alongside existing customer
    and staff accounts.

    Account eligibility is determined using the current
    stored account information rather than information
    supplied by the requesting user.
    """

    driver = load_customer_by_id(driver_id)

    if driver is None:
        raise ResourceNotFoundError(
            "Driver not found"
        )

    if driver.get("role") != DRIVER:
        raise InvalidOperationError(
            "Account does not have the driver role"
        )

    if not driver.get("active", False):
        raise InvalidOperationError(
            "Driver account is inactive"
        )

    return driver



# ============================================================
# Eligible Driver Retrieval
# ============================================================

def get_eligible_drivers(
    user: dict,
) -> list[dict]:
    """
    Retrieve drivers eligible for delivery assignment.

    Args:
        user: Authenticated staff account information.

    Returns:
        A list of eligible driver dictionaries containing
        only their identifiers and display names.

        Drivers are sorted alphabetically by name.

        An empty list if no eligible drivers exist.

    Raises:
        PermissionDeniedError: If the requesting user
            is not authorized to manage deliveries.

    Eligible drivers must:
        - Have the driver account role.
        - Have an active account.

    Drivers may receive multiple assignments before
    dispatch, so existing assignments do not exclude
    them from the returned collection.

    Driver eligibility is verified again when an
    assignment request is processed.
    """

    # Restrict access before retrieving account records.
    require_delivery_staff(user)

    accounts = load_customers()

    drivers = [
        DriverSummary(
            id=account["id"],
            name=account["name"],
        ).model_dump()
        for account in accounts
        if (
            account.get("role") == DRIVER
            and account.get("active") is True
        )
    ]

    # Sort by display name, ignoring capitalization.
    # The identifier provides a deterministic secondary
    # ordering when drivers share the same name.
    drivers.sort(
        key=lambda driver: (
            driver["name"].casefold(),
            driver["id"],
        )
    )

    return drivers


# ============================================================
# Driver Assignment
# ============================================================

def assign_driver(
    delivery_id: str,
    driver_id: str,
    user: dict,
) -> dict:
    """
    Assign or reassign a driver to an existing delivery.

    Args:
        delivery_id: Identifier of the delivery to modify.
        driver_id: Identifier of the proposed driver.
        user: Authenticated staff account information.

    Returns:
        The updated delivery dictionary.

    Raises:
        PermissionDeniedError: If the requesting user
            cannot manage the associated delivery.
        ResourceNotFoundError: If the delivery, associated
            order, or proposed driver does not exist.
        InvalidOperationError: If the delivery, order,
            or proposed driver is ineligible.

    A successful initial assignment changes the delivery
    status from pending to assigned.

    Reassignment is permitted before dispatch and preserves
    the assigned delivery status.

    Reassigning the existing driver is idempotent and
    does not modify the delivery's timestamps.

    Driver assignment does not modify the associated
    order's status.
    """

    # Reject unauthorized accounts before retrieving
    # delivery or driver information.
    require_delivery_staff(user)

    with delivery_transaction():
        delivery = get_delivery(delivery_id)

        order = get_delivery_order(
            delivery["order_id"]
        )

        require_order_management_access(
            order,
            user,
        )

        validate_delivery_assignable(delivery)

        # The associated order must remain eligible.
        # For example, a delivery cannot receive a driver
        # after its associated order has been cancelled.
        validate_order_eligibility(order)

        validate_driver_eligibility(driver_id)

        # Avoid unnecessary writes when the requested
        # assignment already exists.
        if (
            delivery["status"] == ASSIGNED
            and delivery["driver_id"] == driver_id
        ):
            return delivery

        updated = {
            **delivery,
            "driver_id": driver_id,
            "status": ASSIGNED,
            "updated_at": datetime.now(timezone.utc),
        }

        # Validate the updated delivery record and convert
        # its timestamps into JSON-compatible strings.
        record = Delivery(**updated).model_dump(
            mode="json"
        )

        result = update_delivery(record)

        if result is None:
            raise ResourceNotFoundError(
                "Delivery not found"
            )

        return result
