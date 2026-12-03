
"""
Tests for the shopping cart checkout API route.

These tests verify:
    - Successful checkout requests.
    - Serialization of newly created orders.
    - Forwarding authenticated customer information
      to the checkout service.
    - Rejection of unauthenticated requests.
    - Enforcement of customer role restrictions.
    - Translation of checkout validation errors
      into appropriate HTTP responses.

The checkout service is replaced with controlled test
functions where appropriate.

Checkout calculations, cart validation, order persistence,
and cart clearing are tested separately in the checkout
service test suite.

This separation allows the API layer to be tested without
modifying the application's development data.
"""


import pytest

from app.api.routes import checkout as checkout_routes
from app.schemas.order import Order
from app.services.checkout_service import CheckoutValidationError


# ============================================================
# Test Constants
# ============================================================

URL = "/customers/customer-1/checkout"


# ============================================================
# Test Fixtures
# ============================================================

@pytest.fixture
def customer():
    """
    Provide a simulated active customer account.

    The returned authentication context matches the
    structure supplied by get_current_user.
    """

    return {
        "id": "customer-1",
        "role": "customer",
        "active": True,
    }


@pytest.fixture
def sample_order():
    """
    Provide a valid order model for response testing.

    The order includes purchased item information,
    calculated prices, and historical customer and
    restaurant snapshots.

    Using the actual Order model allows the route's
    response serialization to be verified.
    """

    return Order(
        id="order-1",
        customer_id="customer-1",
        restaurant_id=1,
        items=[
            {
                "item_id": "item-a",
                "name": "Burger",
                "description": "Test item",
                "quantity": 2,
                "unit_price": 10.0,
                "total_price": 20.0,
            },
        ],
        subtotal=20.0,
        total=20.0,
        status="placed",
        customer_snapshot={
            "name": "Test Customer",
            "address": "123 Main Street",
        },
        restaurant_snapshot={
            "name": "Test Restaurant",
            "address": "456 Oak Avenue",
        },
    )



@pytest.fixture
def checkout_client(api_client, monkeypatch):
    """
    Provide a checkout test client with a protected
    checkout service dependency.

    The service fails the test if invoked unexpectedly,
    preventing accidental access to development data.
    """

    def fail_if_called(*args, **kwargs):
        pytest.fail(
            "Checkout service should not be called"
        )

    monkeypatch.setattr(
        checkout_routes,
        "checkout",
        fail_if_called,
    )

    return api_client




@pytest.fixture
def authenticated_checkout_client(
    checkout_client,
    customer,
    override_user,
):
    """
    Provide a checkout client authenticated as a customer.
    """

    override_user(
        user_id=customer["id"],
        role=customer["role"],
        active=customer["active"],
    )

    return checkout_client



# ============================================================
# Successful Checkout
# ============================================================

def test_checkout_returns_created_order(
    authenticated_checkout_client,
    sample_order,
    monkeypatch,
):
    """
    Verify that successful checkout returns HTTP 200 and
    the expected serialized order.

    The checkout service is mocked to return a valid
    Order model without accessing persistent storage.
    """

    def mock_checkout(customer_id, user):
        return sample_order

    monkeypatch.setattr(
        checkout_routes,
        "checkout",
        mock_checkout,
    )

    response = authenticated_checkout_client.post(URL)

    assert response.status_code == 200
    assert response.json() == sample_order.model_dump(
        mode="json"
    )


def test_checkout_passes_customer_information_to_service(
    authenticated_checkout_client,
    customer,
    sample_order,
    monkeypatch,
):
    """
    Verify that checkout forwards customer information correctly.

    The route must supply both the customer identifier
    from the URL and the authenticated user's account
    information to the checkout service.

    The service is responsible for verifying the
    relationship between these values.
    """

    received = {}

    def mock_checkout(customer_id, user):
        received["customer_id"] = customer_id
        received["user"] = user

        return sample_order

    monkeypatch.setattr(
        checkout_routes,
        "checkout",
        mock_checkout,
    )

    response = authenticated_checkout_client.post(URL)

    assert response.status_code == 200

    assert received == {
        "customer_id": "customer-1",
        "user": customer,
    }


# ============================================================
# Checkout Authentication
# ============================================================

def test_checkout_without_authentication_returns_401(
    checkout_client,
):
    """
    Verify that unauthenticated users cannot complete checkout.

    Authentication must reject the request before the
    checkout service is invoked.
    """

    response = checkout_client.post(URL)

    assert response.status_code == 401


# ============================================================
# Checkout Role Authorization
# ============================================================


@pytest.mark.parametrize(
    "role",
    [
        "restaurant_owner",
        "admin",
    ],
)
def test_checkout_rejects_non_customer_roles(
    checkout_client,
    override_user,
    role,
):
    """
    Verify that checkout requires the customer role.

    Restaurant owners and administrators must receive
    HTTP 403 without invoking the checkout service.
    """

    override_user(
        user_id="staff-1",
        role=role,
    )

    response = checkout_client.post(URL)

    assert response.status_code == 403



# ============================================================
# Checkout Validation Error Responses
# ============================================================

@pytest.mark.parametrize(
    ("message", "expected_status"),
    [
        # Missing or incomplete cart information.
        ("Active cart not found", 400),
        ("Cannot checkout an empty cart", 400),
        ("Cart is missing a restaurant", 400),

        # Missing or unavailable menu information.
        ("Restaurant not found", 400),
        ("Menu item not found", 400),
        ("Burger is unavailable", 409),

        # Customer authorization failures reported
        # by the checkout service.
        ("Only customers may checkout", 403),
        ("Customer account is inactive", 403),
        ("You do not own this cart", 403),

        # Order persistence and unclassified failures.
        ("Failed to save order: Storage error", 400),
        ("Unexpected checkout validation failure", 400),
    ],
)
def test_checkout_translates_service_errors(
    authenticated_checkout_client,
    monkeypatch,
    message,
    expected_status,
):
    """
    Verify that checkout service exceptions are translated
    into the expected HTTP responses.

    The current checkout route classifies service errors
    using keywords contained in exception messages.

    Each parametrized case represents a supported error
    classification or the default error response.

    The original service exception message should be
    preserved in the HTTP response body.
    """

    def fail_checkout(customer_id, user):
        raise CheckoutValidationError(message)

    monkeypatch.setattr(
        checkout_routes,
        "checkout",
        fail_checkout,
    )

    response = authenticated_checkout_client.post(URL)

    assert response.status_code == expected_status

    assert response.json() == {
        "detail": message
    }
