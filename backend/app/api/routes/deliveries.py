

"""
FastAPI routes for delivery management.

This module provides endpoints for creating and managing
deliveries associated with customer orders.

Available endpoints:
    POST /deliveries:
        Create a delivery for an eligible order.

    PATCH /deliveries/{delivery_id}/driver:
        Assign or reassign a driver to a delivery.
    
    GET /deliveries/drivers:
        Retrieve drivers eligible for delivery assignment.

Delivery management requires an authenticated administrator
or restaurant owner.

Restaurant owners may manage deliveries only for orders
associated with restaurants that they own.

Business-level validation and persistence are delegated
to the delivery service and repository layers.
"""


from fastapi import (
    APIRouter,
    Depends,
    Request,
    status,
)
from fastapi.responses import JSONResponse

from app.api.dependencies import (
    ADMIN,
    RESTAURANT_OWNER,
    require_role,
)
from app.core.exceptions import (
    ApplicationError,
    InvalidOperationError,
    PermissionDeniedError,
    ResourceConflictError,
    ResourceNotFoundError,
)
from app.schemas.delivery import (
    Delivery,
    DeliveryCreate,
    DriverAssignment,
    DriverSummary,
)
from app.services.delivery_service import (
    assign_driver,
    create_delivery,
    get_eligible_drivers,
)


# ============================================================
# Router Configuration
# ============================================================

router = APIRouter(
    prefix="/deliveries",
    tags=["Deliveries"],
)


# ============================================================
# Application Exception Handling
# ============================================================

def application_error_response(
    request: Request,
    error: ApplicationError,
) -> JSONResponse:
    """
    Translate application-level exceptions into HTTP responses.

    Args:
        request: HTTP request associated with the exception.
        error: Application-level exception raised by a
            service or repository.

    Returns:
        A JSON response containing the appropriate HTTP
        status code and error message.

    Registering this handler at the application level
    avoids duplicating exception-handling logic across
    delivery endpoints.
    """

    if isinstance(error, ResourceNotFoundError):
        status_code = status.HTTP_404_NOT_FOUND

    elif isinstance(error, ResourceConflictError):
        status_code = status.HTTP_409_CONFLICT

    elif isinstance(error, InvalidOperationError):
        status_code = status.HTTP_400_BAD_REQUEST

    elif isinstance(error, PermissionDeniedError):
        status_code = status.HTTP_403_FORBIDDEN

    else:
        # Do not expose internal exception information
        # for unrecognized application errors.
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "An internal application error occurred"
            },
        )

    return JSONResponse(
        status_code=status_code,
        content={"detail": str(error)},
    )


# ============================================================
# Delivery Creation
# ============================================================

@router.post(
    "",
    response_model=Delivery,
    status_code=status.HTTP_201_CREATED,
)
def create(
    request: DeliveryCreate,
    user: dict = Depends(  # noqa: B008
        require_role(ADMIN, RESTAURANT_OWNER)
    ),
) -> dict:
    """
    Create a delivery associated with an eligible order.

    Args:
        request: Delivery creation request containing
            the associated order identifier.
        user: Authenticated staff account information.

    Returns:
        The newly created delivery record.

    HTTP Responses:
        201: The delivery was successfully created.
        400: The order is not eligible for delivery.
        401: Authentication credentials are missing
            or invalid.
        403: The user is inactive, does not have an
            authorized role, or does not own the
            associated restaurant.
        404: The associated order does not exist.
        409: The order already has an active delivery.
        422: The request body contains invalid or
            unsupported fields.

    Authentication and role restrictions are enforced
    before invoking the delivery service.

    Restaurant ownership, order eligibility, and active
    delivery validation are performed by the service.
    """

    return create_delivery(
        order_id=request.order_id,
        user=user,
    )



# ============================================================
# Eligible Driver Retrieval
# ============================================================

@router.get(
    "/drivers",
    response_model=list[DriverSummary],
    status_code=status.HTTP_200_OK,
)
def eligible_drivers(
    user: dict = Depends(  # noqa: B008
        require_role(ADMIN, RESTAURANT_OWNER)
    ),
) -> list[dict]:
    """
    Retrieve drivers eligible for delivery assignment.

    Args:
        user: Authenticated staff account information.

    Returns:
        An alphabetically sorted collection of eligible
        drivers containing their identifiers and names.

        An empty collection when no eligible drivers exist.

    HTTP Responses:
        200: Eligible drivers were successfully retrieved.
        401: Authentication credentials are missing
            or invalid.
        403: The account is inactive or does not have
            an authorized staff role.

    Only active accounts with the driver role are
    included in the response.

    Private account information is excluded by both
    the service and the response schema.
    """

    return get_eligible_drivers(user)


# ============================================================
# Driver Assignment
# ============================================================

@router.patch(
    "/{delivery_id}/driver",
    response_model=Delivery,
    status_code=status.HTTP_200_OK,
)
def assign(
    delivery_id: str,
    request: DriverAssignment,
    user: dict = Depends(  # noqa: B008
        require_role(ADMIN, RESTAURANT_OWNER)
    ),
) -> dict:
    """
    Assign or reassign a driver to an existing delivery.

    Args:
        delivery_id: Identifier of the delivery to modify.
        request: Driver assignment request containing
            the proposed driver identifier.
        user: Authenticated staff account information.

    Returns:
        The updated delivery record.

    HTTP Responses:
        200: The driver assignment was successful.
        400: The delivery, associated order, or proposed
            driver is not eligible for assignment.
        401: Authentication credentials are missing
            or invalid.
        403: The user is inactive, does not have an
            authorized role, or does not own the
            associated restaurant.
        404: The requested delivery, associated order,
            or proposed driver does not exist.
        422: The request body contains invalid or
            unsupported fields.

    Driver assignment changes pending deliveries to
    assigned and permits reassignment before dispatch.

    Authentication and role restrictions are enforced
    before invoking the delivery service.

    Restaurant ownership and driver assignment requirements
    are verified by the service.
    """

    return assign_driver(
        delivery_id=delivery_id,
        driver_id=request.driver_id,
        user=user,
    )
