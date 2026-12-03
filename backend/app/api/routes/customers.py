
"""
FastAPI routes for customer account management.

This module provides endpoints for registering, retrieving,
updating, and deactivating customer accounts.

Available endpoints:
    POST /customers/register:
        Register a new customer account.

    GET /customers/{customer_id}:
        Retrieve an existing account.

    PATCH /customers/{customer_id}:
        Update an account's name or delivery address.

    POST /customers/{customer_id}/deactivate:
        Deactivate an existing account.

Registration is publicly accessible. All other endpoints
require an authenticated user.

Authenticated user identity is established through the
supplied access token rather than account identifiers
provided in the request body or URL.

Account ownership and administrative access permissions
are verified by the customer service.

Request validation and response structures are defined
by the customer schemas.
"""


from fastapi import APIRouter, Depends, status

from app.api.dependencies import get_current_user
from app.schemas.customer import (
    Customer,
    CustomerCreate,
    CustomerUpdate,
)
from app.services.customer_service import (
    deactivate_customer,
    get_customer,
    register_customer,
    update_customer,
)


# ============================================================
# Router Configuration
# ============================================================

router = APIRouter()


# ============================================================
# Customer Registration
# ============================================================

@router.post(
    "/customers/register",
    response_model=Customer,
    status_code=status.HTTP_201_CREATED,
    summary="Register a customer account",
    description=(
        "Create a customer account. The password is stored hashed "
        "and is never returned. Returns 400 if the email is already "
        "registered and 422 for invalid input."
    ),
)
def register(customer_data: CustomerCreate):
    """
    Register a new customer account.

    Args:
        customer_data: Validated customer registration information.

    Returns:
        A Customer model representing the newly registered account.

    HTTP Responses:
        201: The customer account was successfully created.
        400: The supplied email address is already registered.
        422: The request failed schema validation.

    Registration does not require an authenticated user.

    The customer service generates the account identifier,
    assigns the customer role, hashes the supplied password,
    and persists the new account.

    The response model excludes passwords and password hashes.
    """

    return register_customer(customer_data)


# ============================================================
# Customer Account Retrieval
# ============================================================

@router.get(
    "/customers/{customer_id}",
    response_model=Customer,
    summary="Get a customer account",
    description="Customers can read only their own account.",
)
def read_customer(
    customer_id: str,
    user: dict = Depends(get_current_user),
):
    """
    Retrieve an existing customer or staff account.

    Args:
        customer_id: Identifier of the requested account.
        user: Authenticated user's account information.

    Returns:
        A Customer model representing the requested account.

    HTTP Responses:
        200: The account was successfully retrieved.
        401: Authentication credentials are missing or invalid.
        403: The user is not authorized to access the account.
        404: The requested account does not exist.

    Authenticated users may retrieve their own accounts.
    Administrators may retrieve any account.

    Authorization is enforced by the customer service before
    the requested account is retrieved from storage.
    """

    return get_customer(customer_id, user)


# ============================================================
# Customer Profile Updates
# ============================================================

@router.patch(
    "/customers/{customer_id}",
    response_model=Customer,
    summary="Update a customer account",
    description=(
        "Update the name and/or delivery address. "
        "Customers can update only their own account."
    ),
)
def edit_customer(
    customer_id: str,
    update_data: CustomerUpdate,
    user: dict = Depends(get_current_user),
):
    """
    Update the editable properties of an existing account.

    Args:
        customer_id: Identifier of the account being updated.
        update_data: Validated partial profile update.
        user: Authenticated user's account information.

    Returns:
        A Customer model representing the updated account.

    HTTP Responses:
        200: The account was successfully updated.
        401: Authentication credentials are missing or invalid.
        403: The user is not authorized to modify the account.
        404: The requested account does not exist.
        422: The request failed schema validation.

    Authenticated users may update their own accounts.
    Administrators may update any account.

    The update schema permits modifications to the account's
    name and delivery address while preventing changes to
    protected account properties.

    Omitted properties retain their existing values.
    """

    return update_customer(
        customer_id,
        update_data,
        user,
    )


# ============================================================
# Customer Account Deactivation
# ============================================================

@router.post(
    "/customers/{customer_id}/deactivate",
    response_model=Customer,
    summary="Deactivate a customer account",
    description=(
        "Mark the account inactive. The record is kept, not deleted. "
        "A deactivated account can no longer sign in or use the API."
    ),
)
def deactivate(
    customer_id: str,
    user: dict = Depends(get_current_user),
):
    """
    Deactivate an existing customer or staff account.

    Args:
        customer_id: Identifier of the account being deactivated.
        user: Authenticated user's account information.

    Returns:
        A Customer model representing the deactivated account.

    HTTP Responses:
        200: The account was successfully deactivated.
        401: Authentication credentials are missing or invalid.
        403: The user is not authorized to deactivate the account.
        404: The requested account does not exist.

    Authenticated users may deactivate their own accounts.
    Administrators may deactivate any account.

    Deactivation changes the account's activation status
    without permanently deleting its stored record.

    Retaining the account record preserves associations with
    existing orders and other historical application data.

    Deactivated accounts cannot authenticate or access
    endpoints that require an active authenticated user.
    """

    return deactivate_customer(customer_id, user)
