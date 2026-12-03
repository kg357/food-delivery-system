
"""
FastAPI routes for customer shopping cart management.

This module provides endpoints for retrieving and modifying
a customer's active shopping cart.

Available endpoints:
    GET /customers/{customer_id}/cart:
        Retrieve or initialize an active shopping cart.

    POST /customers/{customer_id}/cart/items:
        Add a menu item to the shopping cart.

    PATCH /customers/{customer_id}/cart/items/{item_id}:
        Update an existing cart item's quantity.

    DELETE /customers/{customer_id}/cart/items/{item_id}:
        Remove an individual item from the shopping cart.

    DELETE /customers/{customer_id}/cart/items:
        Clear all items from the shopping cart.

All endpoints require authentication with the customer role.

Cart ownership, account activation status, item validation,
and persistent modifications are handled by the cart service.

Custom cart service exceptions are translated into appropriate
HTTP responses through a shared exception handler.
"""


from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse

from app.api.dependencies import CUSTOMER, require_role
from app.repositories.cart_repository import CartRepository
from app.schemas.cart import (
    Cart,
    CartItemCreate,
    CartQuantityUpdate,
)
from app.services.cart_service import (
    CartConflict,
    CartError,
    CartForbidden,
    CartNotFound,
    CartService,
)


# ============================================================
# Router Configuration
# ============================================================

# All cart endpoints share a customer-specific URL prefix.
# The cart tag groups these endpoints in the generated
# OpenAPI documentation.
router = APIRouter(
    prefix="/customers/{customer_id}/cart",
    tags=["cart"],
)


# ============================================================
# Cart Exception Handling
# ============================================================

# Map service-level cart exceptions to their corresponding
# HTTP response status codes.
_ERROR_STATUS = {
    CartForbidden: 403,
    CartNotFound: 404,
    CartConflict: 409,
}


async def cart_error_response(
    request: Request,
    error: CartError,
) -> JSONResponse:
    """
    Translate a cart service exception into an HTTP response.

    Args:
        request: Incoming request associated with the exception.
        error: Cart service exception raised during processing.

    Returns:
        A JSONResponse containing the exception message and
        its associated HTTP status code.

    Supported HTTP responses:
        403: The user is not authorized to access the cart.
        404: The requested cart, restaurant, or item is missing.
        409: The operation conflicts with cart business rules.

    This handler is registered with the main FastAPI application
    to centralize error handling across cart endpoints.
    """

    return JSONResponse(
        {"detail": str(error)},
        status_code=_ERROR_STATUS[type(error)],
    )


# ============================================================
# Cart Service Dependency
# ============================================================

def get_cart_service() -> CartService:
    """
    Provide a cart service configured with the cart repository.

    Returns:
        A CartService instance using the application's
        configured cart storage.

    Defining the service as a FastAPI dependency allows tests
    to substitute an alternative service or repository without
    modifying the route handlers.
    """

    return CartService(CartRepository())


# ============================================================
# Shared Route Dependencies
# ============================================================

# Require an authenticated user with the customer role.
Customer = Annotated[
    dict,
    Depends(require_role(CUSTOMER)),
]

# Supply the configured cart service through dependency injection.
Service = Annotated[
    CartService,
    Depends(get_cart_service),
]


# ============================================================
# Shopping Cart Retrieval
# ============================================================

@router.get("")
def get_cart(
    customer_id: str,
    response: Response,
    user: Customer,
    service: Service,
) -> Cart:
    """
    Retrieve or initialize a customer's active shopping cart.

    Args:
        customer_id: Identifier of the customer owning the cart.
        response: HTTP response object used to configure headers.
        user: Authenticated customer's account information.
        service: Injected cart service.

    Returns:
        The customer's existing cart or a newly initialized cart.

    Access is restricted to the authenticated customer's
    own shopping cart.

    If no cart currently exists, the service initializes
    and persists an empty cart.
    """

    # Prevent browsers and intermediary caches from storing
    # potentially outdated or private shopping cart responses.
    response.headers["Cache-Control"] = "no-store"

    return service.get_or_create(customer_id, user)


# ============================================================
# Cart Item Addition
# ============================================================

@router.post("/items")
def add_item(
    customer_id: str,
    request: CartItemCreate,
    user: Customer,
    service: Service,
) -> Cart:
    """
    Add a menu item to an existing shopping cart.

    Args:
        customer_id: Identifier of the customer owning the cart.
        request: Validated cart item addition request.
        user: Authenticated customer's account information.
        service: Injected cart service.

    Returns:
        The updated shopping cart.

    The cart service verifies ownership, restaurant consistency,
    menu item existence, availability, price, and quantity
    restrictions before modifying the cart.

    Adding an existing menu item increases its quantity.
    """

    return service.add(customer_id, user, request)


# ============================================================
# Cart Item Quantity Updates
# ============================================================

@router.patch("/items/{item_id}")
def update_item(
    customer_id: str,
    item_id: str,
    request: CartQuantityUpdate,
    user: Customer,
    service: Service,
) -> Cart:
    """
    Update the quantity of an existing shopping cart item.

    Args:
        customer_id: Identifier of the customer owning the cart.
        item_id: Identifier of the menu item being updated.
        request: Validated quantity update request.
        user: Authenticated customer's account information.
        service: Injected cart service.

    Returns:
        The updated shopping cart.

    The supplied quantity replaces the item's existing quantity
    rather than increasing it by the supplied amount.

    Quantity restrictions are enforced through the request schema.
    """

    return service.update_quantity(
        customer_id,
        user,
        item_id,
        request,
    )


# ============================================================
# Individual Cart Item Removal
# ============================================================

@router.delete("/items/{item_id}")
def remove_item(
    customer_id: str,
    item_id: str,
    user: Customer,
    service: Service,
) -> Cart:
    """
    Remove an individual menu item from a shopping cart.

    Args:
        customer_id: Identifier of the customer owning the cart.
        item_id: Identifier of the menu item being removed.
        user: Authenticated customer's account information.
        service: Injected cart service.

    Returns:
        The updated shopping cart.

    Removing an item deletes the entire cart entry rather
    than reducing its quantity by one.

    Removing the final item also resets the cart's restaurant
    association through the cart service.
    """

    return service.remove(customer_id, user, item_id)


# ============================================================
# Shopping Cart Clearing
# ============================================================

@router.delete("/items")
def clear_cart(
    customer_id: str,
    user: Customer,
    service: Service,
) -> Cart:
    """
    Remove all items from a customer's shopping cart.

    Args:
        customer_id: Identifier of the customer owning the cart.
        user: Authenticated customer's account information.
        service: Injected cart service.

    Returns:
        The empty shopping cart.

    Clearing a cart removes all items and resets its restaurant
    association while preserving its identifier and customer
    association.

    The underlying cart record is not deleted.
    """

    return service.clear(customer_id, user)
