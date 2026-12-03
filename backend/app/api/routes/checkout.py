
"""
FastAPI routes for shopping cart checkout.

This module provides the endpoint through which an authenticated
customer converts their active shopping cart into an order.

Available endpoints:
    POST /customers/{customer_id}/checkout:
        Validate the customer's cart and create a new order.

Checkout requires authentication with the customer role.

Cart ownership, account activation status, menu item availability,
price calculations, order persistence, and cart clearing are
handled by the checkout service.

Checkout service exceptions are translated into HTTP responses
according to the reported failure condition.
"""


from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import CUSTOMER, require_role
from app.schemas.order import Order
from app.services.checkout_service import (
    CheckoutValidationError,
    checkout,
)


# ============================================================
# Router Configuration
# ============================================================

router = APIRouter()


# ============================================================
# Customer Authentication Dependency
# ============================================================

# Restrict checkout access to authenticated users with
# the customer role.
Customer = Annotated[
    dict,
    Depends(require_role(CUSTOMER)),
]


# ============================================================
# Shopping Cart Checkout
# ============================================================

@router.post(
    "/customers/{customer_id}/checkout",
    response_model=Order,
    summary="Checkout cart into an order",
    description=(
        "Creates an order from the customer's cart. "
        "Cart is cleared only after the order is successfully saved."
    ),
)
def checkout_endpoint(
    customer_id: str,
    user: Customer,
) -> Order:
    """
    Convert a customer's active shopping cart into an order.

    Args:
        customer_id: Identifier of the customer completing checkout.
        user: Authenticated customer's account information.

    Returns:
        An Order model representing the newly created order.

    HTTP Responses:
        200: Checkout completed successfully.
        400: Checkout validation failed or the order could
            not be saved.
        401: Authentication credentials are missing or invalid.
        403: The user is not authorized to complete checkout.
        409: A requested menu item is unavailable.
        422: The request failed FastAPI validation.

    The checkout service validates the customer's cart,
    recalculates prices using current menu information,
    constructs the order, and persists the resulting record.

    Cart contents are cleared only after the order has
    been successfully saved.

    CheckoutValidationError exceptions are classified using
    their message contents to determine the appropriate
    HTTP response status.
    """

    try:
        return checkout(customer_id, user)

    except CheckoutValidationError as error:
        detail = str(error)

        # Missing or incomplete cart and menu information
        # is treated as an invalid checkout request.
        if any(
            w in detail.lower()
            for w in ("not found", "empty", "missing")
        ):
            status = 400

        # Unavailable menu items conflict with the customer's
        # requested purchase.
        elif "unavailable" in detail.lower():
            status = 409

        # Ownership, account activation, and account role
        # violations are treated as authorization failures.
        elif any(
            w in detail.lower()
            for w in ("own", "inactive", "only customers")
        ):
            status = 403

        # Unclassified checkout failures default to HTTP 400.
        else:
            status = 400

        # Preserve the original exception message in the
        # HTTP response and retain the exception chain.
        raise HTTPException(
            status_code=status,
            detail=detail,
        ) from error
