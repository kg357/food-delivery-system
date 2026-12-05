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
    - Verifying delivery retrieval authorization and ownership.
    - Retrieving deliveries associated with an order.
    - Validating driver assignment requirements.
    - Assigning and reassigning drivers to deliveries.
    - Retrieving eligible drivers for delivery assignment.
    - Validating delivery status transitions.
    - Validating driver eligibility before dispatch.
    - Preventing simultaneous dispatched deliveries.
    - Synchronizing associated order statuses.
    - Recording delivery completion timestamps.
    - Cancelling deliveries before dispatch.

Persistent storage is handled by the repository layer.

The service raises application-level exceptions rather
than constructing HTTP responses, allowing delivery
business logic to remain independent of the API layer.
"""



from datetime import datetime, timezone

from app.core.delivery_status import (
    ASSIGNED,
    CANCELLED,
    DEFAULT_STATUS,
    DELIVERED,
    OUT_FOR_DELIVERY,
    PENDING,
    is_valid_transition,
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
    DELIVERED as ORDER_DELIVERED,
    OUT_FOR_DELIVERY as ORDER_OUT_FOR_DELIVERY,
    PREPARING,
    READY,
)
from app.core.roles import (
    ADMIN,
    CUSTOMER,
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
    load_deliveries_by_driver,
    load_deliveries_by_order,
    load_delivery_by_id,
    update_delivery,
    update_delivery_and_order,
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
# Delivery Status Progression Requirements
# ============================================================

# Driver assignment is performed through the dedicated
# assignment operation rather than a general status update.
#
# The status update operation supports dispatch,
# completion, and cancellation.
UPDATABLE_DELIVERY_STATUSES = (
    OUT_FOR_DELIVERY,
    DELIVERED,
    CANCELLED,
)

# Delivery transitions that require corresponding changes
# to the associated order's lifecycle status.
ORDER_STATUS_SYNCHRONIZATION = {
    OUT_FOR_DELIVERY: ORDER_OUT_FOR_DELIVERY,
    DELIVERED: ORDER_DELIVERED,
}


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
# Delivery Retrieval Authorization
# ============================================================

def require_delivery_reader(user: dict) -> None:
    """
    Verify that an account may retrieve delivery information.

    Args:
        user: Authenticated account information.

    Raises:
        PermissionDeniedError: If the account is inactive
            or does not have an authorized retrieval role.

    Customers, restaurant owners, and administrators may
    retrieve delivery information.

    Resource-specific ownership requirements are verified
    separately using the associated order.
    """

    if not user.get("active", False):
        raise PermissionDeniedError(
            "Account is inactive"
        )

    if user.get("role") not in (
        CUSTOMER,
        RESTAURANT_OWNER,
        ADMIN,
    ):
        raise PermissionDeniedError(
            "You do not have permission to access deliveries"
        )


def require_order_delivery_access(
    order: dict,
    user: dict,
) -> None:
    """
    Verify that a user may retrieve an order's deliveries.

    Args:
        order: Associated order record.
        user: Authenticated account information.

    Raises:
        PermissionDeniedError: If the user does not have
            permission to retrieve the associated deliveries.

    Customers may retrieve deliveries associated with
    their own orders.

    Restaurant owners may retrieve deliveries associated
    with restaurants that they own.

    Administrators may retrieve deliveries associated
    with any order.
    """

    require_delivery_reader(user)

    if user["role"] == CUSTOMER:

        # Verify customer ownership through the
        # associated order.
        if order["customer_id"] != user["id"]:
            raise PermissionDeniedError(
                "You do not have permission to access "
                "deliveries for this order"
            )

        return

    # Reuse existing staff authorization and restaurant
    # ownership validation.
    require_order_management_access(
        order,
        user,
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
# Authorized Delivery Retrieval
# ============================================================

def get_delivery_details(delivery_id: str, user: dict) -> dict:
    """
    Retrieve an individual delivery accessible to the requesting user.

    Raises:
        PermissionDeniedError: If the user lacks access.
        ResourceNotFoundError: If the delivery or order is missing.
    """

    # Reject unauthorized roles before retrieving resources.
    require_delivery_reader(user)

    with delivery_transaction():
        delivery = get_delivery(delivery_id)
        order = get_delivery_order(delivery["order_id"])

        require_order_delivery_access(order, user)

        return delivery


# ============================================================
# Order Delivery Retrieval
# ============================================================

def get_order_deliveries(order_id: str, user: dict) -> list[dict]:
    """
    Retrieve all deliveries associated with an accessible order.

    Includes active and historical records, newest first.
    Returns an empty list if the order has no deliveries.

    Raises:
        PermissionDeniedError: If the user lacks access.
        ResourceNotFoundError: If the order does not exist.
    """

    require_delivery_reader(user)

    with delivery_transaction():
        order = get_delivery_order(order_id)
        require_order_delivery_access(order, user)

        deliveries = load_deliveries_by_order(order_id)

        # Parse timestamps for chronological rather than lexical sorting.
        return sorted(
            deliveries,
            key=lambda delivery: (
                Delivery(**delivery).created_at,
                delivery["id"],
            ),
            reverse=True,
        )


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


# ============================================================
# Delivery Status Transition Validation
# ============================================================

def validate_delivery_status_transition(
    delivery: dict,
    new_status: str,
) -> None:
    """
    Verify that the requested delivery transition is valid.

    Args:
        delivery: Existing delivery record.
        new_status: Proposed delivery status.

    Raises:
        InvalidOperationError: If the requested status
            cannot be assigned through the status update
            operation or the transition is prohibited.

    Driver assignment is handled by a dedicated operation.

    All other transitions are validated using the shared
    delivery lifecycle definitions.
    """

    if new_status not in UPDATABLE_DELIVERY_STATUSES:
        raise InvalidOperationError(
            "Delivery status cannot be set through "
            "the status update operation"
        )

    current_status = delivery["status"]

    if not is_valid_transition(
        current_status,
        new_status,
    ):
        raise InvalidOperationError(
            f"Invalid delivery status transition: "
            f"{current_status} to {new_status}"
        )



# ============================================================
# Driver Availability Validation
# ============================================================

def validate_driver_availability(
    driver_id: str,
    delivery_id: str,
) -> None:
    """
    Verify that a driver may dispatch another delivery.

    Args:
        driver_id: Identifier of the assigned driver.
        delivery_id: Identifier of the delivery being
            prepared for dispatch.

    Raises:
        ResourceConflictError: If the driver already has
            another delivery out for delivery.

    Drivers may receive multiple assignments before
    dispatch, but may have only one dispatched delivery
    at a time.

    Availability must be checked while holding the shared
    storage lock to prevent simultaneous dispatch requests
    from bypassing the restriction.
    """

    deliveries = load_deliveries_by_driver(
        driver_id
    )

    for existing in deliveries:

        if (
            existing["id"] != delivery_id
            and existing["status"] == OUT_FOR_DELIVERY
        ):
            raise ResourceConflictError(
                "Driver already has a delivery "
                "out for delivery"
            )



# ============================================================
# Delivery Dispatch Validation
# ============================================================

def validate_delivery_dispatch(
    delivery: dict,
    order: dict,
) -> None:
    """
    Verify that a delivery is ready to be dispatched.

    Args:
        delivery: Existing delivery record.
        order: Associated order record.

    Raises:
        InvalidOperationError: If the order is not ready,
            no driver is assigned, or the assigned driver
            is no longer eligible.
        ResourceNotFoundError: If the assigned driver's
            account no longer exists.
        ResourceConflictError: If the assigned driver
            already has another dispatched delivery.

    Dispatch requires a ready order and an active,
    eligible, available driver.

    Driver eligibility is revalidated at dispatch because
    account information may have changed since assignment.
    """

    order_status = order.get(
        "status",
        DEFAULT_ORDER_STATUS,
    )

    if order_status != READY:
        raise InvalidOperationError(
            "Order must be ready before delivery dispatch"
        )

    driver_id = delivery.get("driver_id")

    if not driver_id:
        raise InvalidOperationError(
            "Delivery must have an assigned driver "
            "before dispatch"
        )

    # The driver's account may have been deactivated
    # or otherwise modified after initial assignment.
    validate_driver_eligibility(
        driver_id
    )

    validate_driver_availability(
        driver_id=driver_id,
        delivery_id=delivery["id"],
    )



# ============================================================
# Delivery Completion Validation
# ============================================================

def validate_delivery_completion(
    delivery: dict,
    order: dict,
) -> None:
    """
    Verify that a dispatched delivery can be completed.

    Args:
        delivery: Existing delivery record.
        order: Associated order record.

    Raises:
        InvalidOperationError: If the associated order
            is not out for delivery or the delivery
            has no assigned driver.

    Both the delivery and its associated order must
    be in the appropriate lifecycle stage.

    Driver account activation is not revalidated during
    completion because account deactivation after dispatch
    must not prevent authorized staff from recording
    a successfully completed delivery.
    """

    if order.get(
        "status",
        DEFAULT_ORDER_STATUS,
    ) != ORDER_OUT_FOR_DELIVERY:
        raise InvalidOperationError(
            "Order must be out for delivery "
            "before delivery completion"
        )

    if not delivery.get("driver_id"):
        raise InvalidOperationError(
            "Delivery must have an assigned driver "
            "before completion"
        )



# ============================================================
# Delivery Status Progression
# ============================================================

def update_delivery_status(
    delivery_id: str,
    new_status: str,
    user: dict,
) -> dict:
    """
    Update an existing delivery's lifecycle status.

    Args:
        delivery_id: Identifier of the delivery to modify.
        new_status: Proposed delivery status.
        user: Authenticated staff account information.

    Returns:
        The updated delivery dictionary.

    Raises:
        PermissionDeniedError: If the requesting user
            cannot manage the associated delivery.
        ResourceNotFoundError: If a required delivery,
            order, or driver record does not exist.
        InvalidOperationError: If the requested transition
            or associated resources are ineligible.
        ResourceConflictError: If the assigned driver
            already has another dispatched delivery.

    Dispatching and completing a delivery also update
    its associated order's lifecycle status.

    Cancelling a delivery before dispatch does not cancel
    the associated order, allowing staff to arrange
    a replacement delivery.

    Delivery completion records a UTC completion timestamp.

    Retrieval, authorization, validation, and persistence
    occur within the shared storage lock.
    """

    # Reject unauthorized staff before retrieving
    # delivery or order records.
    require_delivery_staff(user)

    with delivery_transaction():

        delivery = get_delivery(
            delivery_id
        )

        order = get_delivery_order(
            delivery["order_id"]
        )

        require_order_management_access(
            order,
            user,
        )

        validate_delivery_status_transition(
            delivery,
            new_status,
        )

        # Apply requirements specific to the requested
        # lifecycle transition.
        if new_status == OUT_FOR_DELIVERY:
            validate_delivery_dispatch(
                delivery,
                order,
            )

        elif new_status == DELIVERED:
            validate_delivery_completion(
                delivery,
                order,
            )

        # Use a single UTC timestamp for modification
        # and completion when completing a delivery.
        now = datetime.now(timezone.utc)

        updated_delivery = {
            **delivery,
            "status": new_status,
            "updated_at": now,
        }

        if new_status == DELIVERED:
            updated_delivery["delivered_at"] = now

        # Validate the complete delivery record before
        # performing any persistent modifications.
        delivery_record = Delivery(
            **updated_delivery
        ).model_dump(
            mode="json"
        )

        # Dispatch and completion require the associated
        # order to progress alongside the delivery.
        if new_status in ORDER_STATUS_SYNCHRONIZATION:

            updated_order = {
                **order,
                "status": (
                    ORDER_STATUS_SYNCHRONIZATION[
                        new_status
                    ]
                ),
            }

            return update_delivery_and_order(
                delivery=delivery_record,
                order=updated_order,
                original_order=order,
            )

        # Cancellation modifies only the delivery.
        result = update_delivery(
            delivery_record
        )

        if result is None:
            raise ResourceNotFoundError(
                "Delivery not found"
            )

        return result
