
"""
FastAPI routes for customer order retrieval.

This module provides endpoints for retrieving individual
orders and customer order histories.

Available endpoints:
    GET /orders/{order_id}:
        Retrieve an individual order.

    GET /customers/{customer_id}/orders:
        Retrieve all orders associated with a customer.
    
    GET /orders/{order_id}/deliveries:
        Retrieve deliveries associated with an order.

Both endpoints require authentication with the customer role.

Customers may retrieve only their own orders and order
histories. Ownership checks are performed within the route
handlers using the authenticated user's identifier.

Individual order retrieval, order status retrieval, and
customer order histories require customer authentication.

Order delivery retrieval is available to customers,
restaurant owners, and administrators, subject to
resource-specific ownership requirements.
"""


from fastapi import APIRouter, Depends, HTTPException, status

from app.api.dependencies import (
    ADMIN,
    CUSTOMER,
    RESTAURANT_OWNER,
    require_role,
)
from app.schemas.order import OrderStatusResponse
from app.services.order_service import (
    get_order,
    get_order_status,
    get_orders_by_customer,
)
from app.schemas.delivery import Delivery

from app.services.delivery_service import (
    get_order_deliveries,
)


# ============================================================
# Router Configuration
# ============================================================

router = APIRouter()


# ============================================================
# Individual Order Retrieval
# ============================================================

@router.get("/orders/{order_id}")
def order_details(
    order_id: str,
    user: dict = Depends(require_role(CUSTOMER)),  # noqa: B008
):
    """
    Retrieve an individual order belonging to the customer.

    Args:
        order_id: Unique identifier of the requested order.
        user: Authenticated customer's account information.

    Returns:
        A dictionary representing the requested order.

    HTTP Responses:
        200: The order was successfully retrieved.
        401: Authentication credentials are missing or invalid.
        403: The user does not have the customer role or does
            not own the requested order, or is inactive.
        404: The requested order does not exist.

    The order is retrieved before ownership is verified
    because its customer association is contained within
    the stored order record.

    Customer identity is established through the authentication
    dependency rather than an identifier supplied by the client.
    """

    try:
        order = get_order(order_id)

        # Prevent customers from accessing orders associated
        # with another customer's account.
        if order["customer_id"] != user["id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this order.",
            )

        return order

    except ValueError as error:
        # Translate a missing-order service error into
        # an HTTP missing-resource response.
        raise HTTPException(
            status_code=404,
            detail=str(error),
        ) from error


# ============================================================
# Order Status Retrieval
# ============================================================

@router.get(
    "/orders/{order_id}/status",
    response_model=OrderStatusResponse,
)
def order_status(
    order_id: str,
    user: dict = Depends(require_role(CUSTOMER)),  # noqa: B008
):
    """
    Retrieve the current status of an order owned by the customer.

    Args:
        order_id: Unique identifier of the requested order.
        user: Authenticated customer's account information.

    Returns:
        The order's identifier and current status.

    HTTP Responses:
        200: The order status was successfully retrieved.
        401: Authentication credentials are missing or invalid.
        403: The user does not have the customer role, does
            not own the requested order, or is inactive.
        404: The requested order does not exist.

    Ownership is checked the same way as for individual order
    retrieval. The response contains only the order identifier
    and its status.
    """

    try:
        order = get_order_status(order_id)

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(error),
        ) from error

    if order["customer_id"] != user["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this order.",
        )

    return {"id": order["id"], "status": order["status"]}



# ============================================================
# Order Delivery Retrieval
# ============================================================

@router.get(
    "/orders/{order_id}/deliveries",
    response_model=list[Delivery],
    status_code=status.HTTP_200_OK,
)
def order_deliveries(
    order_id: str,
    user: dict = Depends(  # noqa: B008
        require_role(
            CUSTOMER,
            ADMIN,
            RESTAURANT_OWNER,
        )
    ),
) -> list[dict]:
    """
    Retrieve deliveries associated with an order.

    Args:
        order_id: Identifier of the associated order.
        user: Authenticated account information.

    Returns:
        All deliveries associated with the requested
        order, sorted from newest to oldest.

        An empty collection if the order does not
        have any associated deliveries.

    HTTP Responses:
        200: Associated deliveries were successfully
            retrieved.
        401: Authentication credentials are missing
            or invalid.
        403: The account is inactive or does not have
            permission to access the order's deliveries.
        404: The associated order does not exist.

    Customers may retrieve deliveries associated with
    their own orders.

    Restaurant owners may retrieve deliveries associated
    with restaurants that they own.

    Administrators may retrieve deliveries associated
    with any order.

    Ownership validation and delivery retrieval are
    delegated to the delivery service.
    """

    return get_order_deliveries(
        order_id=order_id,
        user=user,
    )


# ============================================================
# Customer Order History Retrieval
# ============================================================

@router.get("/customers/{customer_id}/orders")
def customer_orders(
    customer_id: str,
    user: dict = Depends(  # noqa: B008
        require_role(CUSTOMER)  # noqa: B008
    ),
):
    """
    Retrieve the authenticated customer's complete order history.

    Args:
        customer_id: Identifier of the customer whose order
            history is being requested.
        user: Authenticated customer's account information.

    Returns:
        A list of order dictionaries associated with the
        supplied customer identifier.

        An empty list if the customer has no recorded orders.

    HTTP Responses:
        200: The order history was successfully retrieved.
        401: Authentication credentials are missing or invalid.
        403: The user does not have the customer role, requests
            another customer's order history, or is inactive.

    Unlike individual order retrieval, the requested customer
    identifier is available directly from the URL. Ownership
    can therefore be verified before accessing order storage.
    """

    # Compare the requested account identifier against the
    # authenticated user's identity before retrieving orders.
    if customer_id != user["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "You do not have permission "
                "to access this order history"
            ),
        )

    return get_orders_by_customer(customer_id)
