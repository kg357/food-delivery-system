
"""
Tests for delivery management API endpoints.

These tests verify:
    - Successful delivery creation.
    - HTTP response codes and response schemas.
    - Authentication and account activation requirements.
    - Staff role restrictions.
    - Restaurant ownership restrictions.
    - Order eligibility validation.
    - Duplicate active delivery prevention.
    - Request body validation.
    - Individual delivery retrieval.
    - Order-specific delivery retrieval.
    - Customer and restaurant ownership restrictions.
    - Historical delivery retrieval.
    - Delivery retrieval authentication.
    - Delivery status update requests.
    - Delivery lifecycle progression.
    - Order status synchronization.
    - Driver availability conflict responses.
    - Status update request validation.
    - Status update authentication and authorization.

Tests exercise FastAPI routes, authentication dependencies,
delivery services, and repositories using isolated storage.
"""


from datetime import datetime, timedelta

import pytest

from app.repositories.delivery_repository import (
    load_deliveries,
    load_delivery_by_id,
    save_deliveries,
)

from app.repositories.order_repository import (
    load_order_by_id,
    load_orders,
)


# ============================================================
# Isolated Delivery API Storage
# ============================================================

@pytest.fixture
def delivery_api(
    authenticated_api_client,
    set_order_status,
):
    """
    Configure a delivery API client with isolated storage.

    Shared delivery service fixtures redirect repository
    operations to temporary JSON files.

    Authentication remains enabled so that requests
    require valid credentials associated with stored accounts.

    Orders 1 and 2 are prepared for delivery creation,
    while Order 3 remains in the placed status.
    """

    set_order_status("order-1", "ready")
    set_order_status("order-2", "ready")

    return authenticated_api_client


@pytest.fixture
def assignment_api(
    delivery_api,
    pending_delivery,
    driver_accounts,
):
    """
    Provide an authenticated API testing environment
    containing a pending delivery and test driver accounts.

    Returns:
        A tuple containing the API client, existing
        delivery record, and test driver accounts.

    Shared fixtures ensure that all operations use the
    same isolated storage throughout each test.
    """

    return (
        delivery_api,
        pending_delivery,
        driver_accounts,
    )


@pytest.fixture
def retrieval_api(
    authenticated_api_client,
    retrieval_storage,
):
    """
    Provide an authenticated API testing environment
    containing existing orders and delivery records.

    Unlike the delivery creation fixture, this fixture
    does not modify order eligibility statuses.

    Delivery retrieval remains available regardless
    of the associated order's current lifecycle status.
    """

    return authenticated_api_client



# ============================================================
# Delivery Progression Fixtures
# ============================================================

@pytest.fixture
def progression_api(
    authenticated_api_client,
    assigned_delivery,
):
    """
    Provide an authenticated API testing environment
    containing an assigned delivery and ready order.
    """

    return authenticated_api_client, assigned_delivery


@pytest.fixture
def dispatched_api(
    authenticated_api_client,
    dispatched_delivery,
):
    """
    Provide an authenticated API testing environment
    containing a dispatched delivery and order.
    """

    return authenticated_api_client, dispatched_delivery


# ============================================================
# Authentication Fixtures
# ============================================================

@pytest.fixture
def admin_headers(add_account, auth_headers):
    """
    Provide authentication headers for an active
    administrator account.
    """

    add_account(
        account_id="admin-1",
        role="admin",
    )

    return auth_headers(
        "admin-1",
        role="admin",
    )


@pytest.fixture
def owner_headers(add_account, auth_headers):
    """
    Provide authentication headers for the owner
    of Restaurant 1.
    """

    add_account(
        account_id="owner1",
        role="restaurant_owner",
    )

    return auth_headers(
        "owner1",
        role="restaurant_owner",
    )


@pytest.fixture
def customer_headers(add_account, auth_headers):
    """
    Provide authentication headers for a customer account.
    """

    add_account(
        account_id="customer-1",
        role="customer",
    )

    return auth_headers(
        "customer-1",
        role="customer",
    )


# ============================================================
# Successful Delivery Creation
# ============================================================

def test_admin_can_create_delivery(
    delivery_api,
    admin_headers,
):
    """
    Verify that an administrator can create a delivery
    for an eligible order.
    """

    response = delivery_api.post(
        "/deliveries",
        json={
            "order_id": "order-1",
        },
        headers=admin_headers,
    )

    assert response.status_code == 201

    body = response.json()

    assert body["order_id"] == "order-1"
    assert body["status"] == "pending"
    assert body["driver_id"] is None
    assert body["delivered_at"] is None

    assert body["id"]
    assert body["created_at"]
    assert body["updated_at"]

    assert load_deliveries() == [body]


def test_delivery_creation_response_fields(
    delivery_api,
    admin_headers,
):
    """
    Verify that the delivery response contains the
    expected public delivery fields.
    """

    response = delivery_api.post(
        "/deliveries",
        json={"order_id": "order-1"},
        headers=admin_headers,
    )

    assert response.status_code == 201

    assert set(response.json()) == {
        "id",
        "order_id",
        "driver_id",
        "status",
        "created_at",
        "updated_at",
        "delivered_at",
    }


def test_owner_can_create_delivery(
    delivery_api,
    owner_headers,
):
    """
    Verify that restaurant owners can create deliveries
    for orders associated with their own restaurants.
    """

    response = delivery_api.post(
        "/deliveries",
        json={"order_id": "order-1"},
        headers=owner_headers,
    )

    assert response.status_code == 201

    assert response.json()["order_id"] == "order-1"
    assert len(load_deliveries()) == 1


def test_admin_can_create_deliveries_for_multiple_restaurants(
    delivery_api,
    admin_headers,
):
    """
    Verify that administrators are not restricted
    to a particular restaurant.
    """

    for order_id in (
        "order-1",
        "order-2",
    ):
        response = delivery_api.post(
            "/deliveries",
            json={"order_id": order_id},
            headers=admin_headers,
        )

        assert response.status_code == 201

    assert len(load_deliveries()) == 2


# ============================================================
# Authentication Requirements
# ============================================================

def test_create_delivery_requires_authentication(
    delivery_api,
):
    """
    Verify that unauthenticated requests are rejected.
    """

    response = delivery_api.post(
        "/deliveries",
        json={"order_id": "order-1"},
    )

    assert response.status_code == 401
    assert load_deliveries() == []


def test_create_delivery_rejects_invalid_token(
    delivery_api,
):
    """
    Verify that invalid access tokens cannot be used
    to create delivery records.
    """

    response = delivery_api.post(
        "/deliveries",
        json={"order_id": "order-1"},
        headers={
            "Authorization": "Bearer invalid-token",
        },
    )

    assert response.status_code == 401
    assert load_deliveries() == []


def test_create_delivery_rejects_nonexistent_account(
    delivery_api,
    auth_headers,
):
    """
    Verify that a signed token does not grant access
    when its associated account does not exist.
    """

    headers = auth_headers(
        "missing-admin",
        role="admin",
    )

    response = delivery_api.post(
        "/deliveries",
        json={"order_id": "order-1"},
        headers=headers,
    )

    assert response.status_code == 401
    assert load_deliveries() == []


@pytest.mark.parametrize(
    "role",
    [
        "admin",
        "restaurant_owner",
    ],
)
def test_create_delivery_rejects_inactive_staff(
    delivery_api,
    add_account,
    auth_headers,
    role,
):
    """
    Verify that inactive staff accounts cannot
    create deliveries using signed access tokens.
    """

    add_account(
        account_id="owner1",
        role=role,
        active=False,
    )

    headers = auth_headers(
        "owner1",
        role=role,
    )

    response = delivery_api.post(
        "/deliveries",
        json={"order_id": "order-1"},
        headers=headers,
    )

    assert response.status_code == 403
    assert load_deliveries() == []


# ============================================================
# Staff Authorization and Restaurant Ownership
# ============================================================

def test_customer_cannot_create_delivery(
    delivery_api,
    customer_headers,
):
    """
    Verify that customers cannot create deliveries,
    even for their own orders.
    """

    response = delivery_api.post(
        "/deliveries",
        json={"order_id": "order-1"},
        headers=customer_headers,
    )

    assert response.status_code == 403
    assert load_deliveries() == []


def test_owner_cannot_create_other_restaurant_delivery(
    delivery_api,
    owner_headers,
):
    """
    Verify that restaurant owners cannot create deliveries
    for orders belonging to another restaurant.
    """

    response = delivery_api.post(
        "/deliveries",
        json={"order_id": "order-2"},
        headers=owner_headers,
    )

    assert response.status_code == 403
    assert load_deliveries() == []


def test_customer_cannot_use_creation_to_lookup_order(
    delivery_api,
    customer_headers,
):
    """
    Verify that unauthorized customers receive the
    same response for existing and nonexistent orders.
    """

    for order_id in (
        "order-1",
        "missing-order",
    ):
        response = delivery_api.post(
            "/deliveries",
            json={"order_id": order_id},
            headers=customer_headers,
        )

        assert response.status_code == 403

    assert load_deliveries() == []


# ============================================================
# Order Eligibility
# ============================================================

def test_create_delivery_order_not_found(
    delivery_api,
    admin_headers,
):
    """
    Verify that nonexistent orders produce an HTTP 404
    response without creating a delivery.
    """

    response = delivery_api.post(
        "/deliveries",
        json={"order_id": "missing-order"},
        headers=admin_headers,
    )

    assert response.status_code == 404

    assert response.json()["detail"] == (
        "Order not found"
    )

    assert load_deliveries() == []


def test_create_delivery_ineligible_order(
    delivery_api,
    admin_headers,
):
    """
    Verify that orders in the placed status cannot
    receive a delivery.
    """

    response = delivery_api.post(
        "/deliveries",
        json={"order_id": "order-3"},
        headers=admin_headers,
    )

    assert response.status_code == 400

    assert response.json()["detail"] == (
        "Order is not eligible for delivery creation"
    )

    assert load_deliveries() == []


# ============================================================
# Duplicate Active Deliveries
# ============================================================

def test_create_delivery_rejects_duplicate(
    delivery_api,
    admin_headers,
):
    """
    Verify that repeated delivery creation requests
    produce an HTTP 409 conflict response.
    """

    body = {
        "order_id": "order-1",
    }

    first = delivery_api.post(
        "/deliveries",
        json=body,
        headers=admin_headers,
    )

    second = delivery_api.post(
        "/deliveries",
        json=body,
        headers=admin_headers,
    )

    assert first.status_code == 201
    assert second.status_code == 409

    assert second.json()["detail"] == (
        "Order already has an active delivery"
    )

    assert load_deliveries() == [
        first.json(),
    ]


def test_create_delivery_after_cancelled_delivery(
    delivery_api,
    admin_headers,
    delivery_data,
):
    """
    Verify that a new delivery can be created for an
    eligible order with a cancelled historical delivery.
    """

    cancelled = delivery_data[0]

    save_deliveries([cancelled])

    response = delivery_api.post(
        "/deliveries",
        json={"order_id": "order-1"},
        headers=admin_headers,
    )

    assert response.status_code == 201

    body = response.json()

    assert body["id"] != cancelled["id"]
    assert body["status"] == "pending"

    assert load_deliveries() == [
        cancelled,
        body,
    ]


# ============================================================
# Request Body Validation
# ============================================================

@pytest.mark.parametrize(
    "body",
    [
        {},
        {"order_id": ""},
        {"order_id": " "},
        {"order_id": None},
        {"order_id": 123},
        {
            "order_id": "order-1",
            "id": "custom-id",
        },
        {
            "order_id": "order-1",
            "driver_id": "driver-1",
        },
        {
            "order_id": "order-1",
            "status": "delivered",
        },
        {
            "order_id": "order-1",
            "created_at": "2026-01-01T10:00:00Z",
        },
    ],
)
def test_create_delivery_rejects_invalid_body(
    delivery_api,
    admin_headers,
    body,
):
    """
    Verify that invalid creation requests produce
    HTTP 422 validation responses.

    Clients cannot supply fields that are managed
    exclusively by the delivery service.
    """

    response = delivery_api.post(
        "/deliveries",
        json=body,
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert load_deliveries() == []



# ============================================================
# Successful Driver Assignment
# ============================================================

def test_admin_can_assign_driver(
    assignment_api,
    admin_headers,
):
    """
    Verify that an administrator can assign an eligible
    driver through the delivery assignment endpoint.
    """

    client, delivery, drivers = assignment_api

    driver_id = drivers["active"]["id"]

    response = client.patch(
        f"/deliveries/{delivery['id']}/driver",
        json={"driver_id": driver_id},
        headers=admin_headers,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["driver_id"] == driver_id
    assert body["status"] == "assigned"
    assert body["id"] == delivery["id"]
    assert body["order_id"] == delivery["order_id"]

    assert load_delivery_by_id(
        delivery["id"]
    ) == body


def test_owner_can_assign_driver(
    assignment_api,
    owner_headers,
):
    """
    Verify that a restaurant owner may assign a driver
    to a delivery belonging to their restaurant.
    """

    client, delivery, drivers = assignment_api

    response = client.patch(
        f"/deliveries/{delivery['id']}/driver",
        json={
            "driver_id": drivers["active"]["id"],
        },
        headers=owner_headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "assigned"


def test_api_can_reassign_driver(
    assignment_api,
    admin_headers,
):
    """
    Verify that drivers can be reassigned before
    the associated delivery has been dispatched.
    """

    client, delivery, drivers = assignment_api

    endpoint = f"/deliveries/{delivery['id']}/driver"

    first = client.patch(
        endpoint,
        json={
            "driver_id": drivers["active"]["id"],
        },
        headers=admin_headers,
    )

    second = client.patch(
        endpoint,
        json={
            "driver_id": drivers["alternative"]["id"],
        },
        headers=admin_headers,
    )

    assert first.status_code == 200
    assert second.status_code == 200

    assert second.json()["driver_id"] == (
        drivers["alternative"]["id"]
    )

    assert second.json()["status"] == "assigned"
    assert load_deliveries() == [second.json()]


def test_api_repeated_driver_assignment_is_idempotent(
    assignment_api,
    admin_headers,
):
    """
    Verify that repeating a valid assignment produces
    the same delivery record without unnecessary changes.
    """

    client, delivery, drivers = assignment_api

    endpoint = f"/deliveries/{delivery['id']}/driver"

    body = {
        "driver_id": drivers["active"]["id"],
    }

    first = client.patch(
        endpoint,
        json=body,
        headers=admin_headers,
    )

    second = client.patch(
        endpoint,
        json=body,
        headers=admin_headers,
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()

    assert load_deliveries() == [first.json()]


# ============================================================
# Driver Assignment Authentication
# ============================================================

def test_assign_driver_requires_authentication(
    assignment_api,
):
    """
    Verify that unauthenticated users cannot assign
    drivers to deliveries.
    """

    client, delivery, drivers = assignment_api

    response = client.patch(
        f"/deliveries/{delivery['id']}/driver",
        json={
            "driver_id": drivers["active"]["id"],
        },
    )

    assert response.status_code == 401
    assert load_deliveries() == [delivery]


def test_assign_driver_rejects_invalid_token(
    assignment_api,
):
    """
    Verify that invalid bearer tokens cannot be used
    to assign drivers.
    """

    client, delivery, drivers = assignment_api

    response = client.patch(
        f"/deliveries/{delivery['id']}/driver",
        json={
            "driver_id": drivers["active"]["id"],
        },
        headers={
            "Authorization": "Bearer invalid-token",
        },
    )

    assert response.status_code == 401
    assert load_deliveries() == [delivery]


@pytest.mark.parametrize(
    "role",
    [
        "admin",
        "restaurant_owner",
    ],
)
def test_assign_driver_rejects_inactive_staff(
    assignment_api,
    add_account,
    auth_headers,
    role,
):
    """
    Verify that inactive staff accounts cannot assign
    drivers using previously issued access tokens.
    """

    client, delivery, drivers = assignment_api

    add_account(
        account_id="owner1",
        role=role,
        active=False,
    )

    response = client.patch(
        f"/deliveries/{delivery['id']}/driver",
        json={
            "driver_id": drivers["active"]["id"],
        },
        headers=auth_headers(
            "owner1",
            role=role,
        ),
    )

    assert response.status_code == 403
    assert load_deliveries() == [delivery]


# ============================================================
# Driver Assignment Authorization
# ============================================================

def test_customer_cannot_assign_driver(
    assignment_api,
    customer_headers,
):
    """
    Verify that customers cannot assign drivers,
    including to deliveries for their own orders.
    """

    client, delivery, drivers = assignment_api

    response = client.patch(
        f"/deliveries/{delivery['id']}/driver",
        json={
            "driver_id": drivers["active"]["id"],
        },
        headers=customer_headers,
    )

    assert response.status_code == 403
    assert load_deliveries() == [delivery]


def test_driver_cannot_assign_themselves(
    assignment_api,
    auth_headers,
):
    """
    Verify that a driver cannot assign themselves
    to a delivery.
    """

    client, delivery, drivers = assignment_api

    driver_id = drivers["active"]["id"]

    response = client.patch(
        f"/deliveries/{delivery['id']}/driver",
        json={"driver_id": driver_id},
        headers=auth_headers(
            driver_id,
            role="driver",
        ),
    )

    assert response.status_code == 403
    assert load_deliveries() == [delivery]


def test_other_restaurant_owner_cannot_assign_driver(
    assignment_api,
    add_account,
    auth_headers,
):
    """
    Verify that restaurant owners cannot assign drivers
    to deliveries belonging to unrelated restaurants.
    """

    client, delivery, drivers = assignment_api

    add_account(
        account_id="owner2",
        role="restaurant_owner",
    )

    response = client.patch(
        f"/deliveries/{delivery['id']}/driver",
        json={
            "driver_id": drivers["active"]["id"],
        },
        headers=auth_headers(
            "owner2",
            role="restaurant_owner",
        ),
    )

    assert response.status_code == 403
    assert load_deliveries() == [delivery]


# ============================================================
# Invalid Driver Assignments
# ============================================================

@pytest.mark.parametrize(
    "driver_key, expected_status",
    [
        ("inactive", 400),
        ("customer", 400),
        ("missing", 404),
    ],
)
def test_api_rejects_ineligible_driver(
    assignment_api,
    admin_headers,
    driver_key,
    expected_status,
):
    """
    Verify that missing, inactive, and non-driver
    accounts cannot receive delivery assignments.
    """

    client, delivery, drivers = assignment_api

    if driver_key == "missing":
        driver_id = "missing-driver"

    else:
        driver_id = drivers[driver_key]["id"]

    response = client.patch(
        f"/deliveries/{delivery['id']}/driver",
        json={"driver_id": driver_id},
        headers=admin_headers,
    )

    assert response.status_code == expected_status
    assert load_deliveries() == [delivery]


def test_assign_driver_delivery_not_found(
    assignment_api,
    admin_headers,
):
    """
    Verify that assigning a driver to a nonexistent
    delivery returns HTTP 404.
    """

    client, delivery, drivers = assignment_api

    response = client.patch(
        "/deliveries/missing-delivery/driver",
        json={
            "driver_id": drivers["active"]["id"],
        },
        headers=admin_headers,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Delivery not found"
    )

    assert load_deliveries() == [delivery]


@pytest.mark.parametrize(
    "delivery_status",
    [
        "out_for_delivery",
        "delivered",
        "cancelled",
    ],
)
def test_api_rejects_ineligible_delivery_assignment(
    assignment_api,
    admin_headers,
    delivery_status,
):
    """
    Verify that dispatched and terminal deliveries
    cannot receive another driver assignment.
    """

    client, delivery, drivers = assignment_api

    original = {
        **delivery,
        "driver_id": drivers["active"]["id"],
        "status": delivery_status,
    }

    if delivery_status == "delivered":
        original["delivered_at"] = (
            original["updated_at"]
        )

    save_deliveries([original])

    response = client.patch(
        f"/deliveries/{delivery['id']}/driver",
        json={
            "driver_id": drivers["alternative"]["id"],
        },
        headers=admin_headers,
    )

    assert response.status_code == 400
    assert load_deliveries() == [original]


def test_api_rejects_assignment_for_cancelled_order(
    assignment_api,
    admin_headers,
    set_order_status,
):
    """
    Verify that a delivery cannot receive a driver
    after its associated order has been cancelled.
    """

    client, delivery, drivers = assignment_api

    set_order_status(
        delivery["order_id"],
        "cancelled",
    )

    response = client.patch(
        f"/deliveries/{delivery['id']}/driver",
        json={
            "driver_id": drivers["active"]["id"],
        },
        headers=admin_headers,
    )

    assert response.status_code == 400
    assert load_deliveries() == [delivery]


# ============================================================
# Driver Assignment Request Validation
# ============================================================

@pytest.mark.parametrize(
    "body",
    [
        {},
        {"driver_id": ""},
        {"driver_id": " "},
        {"driver_id": None},
        {"driver_id": 123},
        {
            "driver_id": "driver-1",
            "status": "delivered",
        },
        {
            "driver_id": "driver-1",
            "order_id": "order-2",
        },
        {
            "driver_id": "driver-1",
            "updated_at": "2026-01-01T10:00:00Z",
        },
    ],
)
def test_assign_driver_rejects_invalid_request_body(
    assignment_api,
    admin_headers,
    body,
):
    """
    Verify that malformed driver assignment requests
    produce HTTP 422 validation responses.

    Clients cannot use the assignment endpoint to
    modify unrelated delivery properties.
    """

    client, delivery, drivers = assignment_api

    response = client.patch(
        f"/deliveries/{delivery['id']}/driver",
        json=body,
        headers=admin_headers,
    )

    assert response.status_code == 422
    assert load_deliveries() == [delivery]


# ============================================================
# Successful Driver Discovery
# ============================================================

def test_admin_can_retrieve_eligible_drivers(
    delivery_api,
    driver_accounts,
    admin_headers,
):
    """
    Verify that administrators can retrieve the
    collection of eligible drivers.
    """

    response = delivery_api.get(
        "/deliveries/drivers",
        headers=admin_headers,
    )

    assert response.status_code == 200

    assert response.json() == [
        {
            "id": driver_accounts["active"]["id"],
            "name": driver_accounts["active"]["name"],
        },
        {
            "id": driver_accounts["alternative"]["id"],
            "name": driver_accounts["alternative"]["name"],
        },
    ]


def test_owner_can_retrieve_eligible_drivers(
    delivery_api,
    driver_accounts,
    owner_headers,
):
    """
    Verify that restaurant owners can retrieve
    eligible drivers for delivery assignment.
    """

    response = delivery_api.get(
        "/deliveries/drivers",
        headers=owner_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_driver_discovery_without_eligible_drivers(
    delivery_api,
    admin_headers,
):
    """
    Verify that an empty eligible driver collection
    produces a successful response containing an
    empty list.
    """

    response = delivery_api.get(
        "/deliveries/drivers",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json() == []


def test_driver_discovery_response_fields(
    delivery_api,
    driver_accounts,
    admin_headers,
):
    """
    Verify that driver discovery responses exclude
    private account information.
    """

    response = delivery_api.get(
        "/deliveries/drivers",
        headers=admin_headers,
    )

    assert response.status_code == 200

    body = response.json()

    assert len(body) == 2

    for driver in body:
        assert set(driver) == {
            "id",
            "name",
        }


def test_driver_discovery_returns_sorted_collection(
    delivery_api,
    add_account,
    admin_headers,
):
    """
    Verify that eligible driver responses are sorted
    alphabetically by display name.
    """

    add_account(
        account_id="driver-1",
        role="driver",
        name="Zachary",
    )

    add_account(
        account_id="driver-2",
        role="driver",
        name="Alice",
    )

    response = delivery_api.get(
        "/deliveries/drivers",
        headers=admin_headers,
    )

    assert response.status_code == 200

    assert [
        driver["name"]
        for driver in response.json()
    ] == [
        "Alice",
        "Zachary",
    ]


def test_driver_discovery_preserves_delivery_storage(
    assignment_api,
    admin_headers,
):
    """
    Verify that retrieving eligible drivers does not
    modify existing delivery records.
    """

    client, delivery, drivers = assignment_api

    response = client.get(
        "/deliveries/drivers",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert load_deliveries() == [delivery]


# ============================================================
# Driver Discovery Authentication
# ============================================================

def test_driver_discovery_requires_authentication(
    delivery_api,
):
    """
    Verify that unauthenticated users cannot retrieve
    eligible driver information.
    """

    response = delivery_api.get(
        "/deliveries/drivers",
    )

    assert response.status_code == 401


def test_driver_discovery_rejects_invalid_token(
    delivery_api,
):
    """
    Verify that invalid bearer tokens cannot be used
    to retrieve eligible drivers.
    """

    response = delivery_api.get(
        "/deliveries/drivers",
        headers={
            "Authorization": "Bearer invalid-token",
        },
    )

    assert response.status_code == 401


def test_driver_discovery_rejects_nonexistent_account(
    delivery_api,
    auth_headers,
):
    """
    Verify that signed tokens associated with
    nonexistent accounts do not grant access.
    """

    response = delivery_api.get(
        "/deliveries/drivers",
        headers=auth_headers(
            "missing-admin",
            role="admin",
        ),
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "role",
    [
        "admin",
        "restaurant_owner",
    ],
)
def test_driver_discovery_rejects_inactive_staff(
    delivery_api,
    add_account,
    auth_headers,
    role,
):
    """
    Verify that inactive staff accounts cannot retrieve
    eligible drivers using signed access tokens.
    """

    account = add_account(
        account_id="inactive-staff",
        role=role,
        active=False,
    )

    response = delivery_api.get(
        "/deliveries/drivers",
        headers=auth_headers(
            account["id"],
            role=role,
        ),
    )

    assert response.status_code == 403


# ============================================================
# Driver Discovery Authorization
# ============================================================

def test_customer_cannot_retrieve_eligible_drivers(
    delivery_api,
    customer_headers,
):
    """
    Verify that customers cannot access the staff
    driver discovery endpoint.
    """

    response = delivery_api.get(
        "/deliveries/drivers",
        headers=customer_headers,
    )

    assert response.status_code == 403


def test_driver_cannot_retrieve_eligible_drivers(
    delivery_api,
    driver_accounts,
    auth_headers,
):
    """
    Verify that possessing the driver role does not
    grant access to staff driver discovery operations.
    """

    response = delivery_api.get(
        "/deliveries/drivers",
        headers=auth_headers(
            driver_accounts["active"]["id"],
            role="driver",
        ),
    )

    assert response.status_code == 403


# ============================================================
# Individual Delivery Retrieval
# ============================================================

def test_admin_can_retrieve_delivery(
    retrieval_api,
    delivery_data,
    admin_headers,
):
    """
    Verify that administrators can retrieve an
    individual delivery through the delivery API.
    """

    expected = delivery_data[1]

    response = retrieval_api.get(
        f"/deliveries/{expected['id']}",
        headers=admin_headers,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["id"] == expected["id"]
    assert body["order_id"] == expected["order_id"]
    assert body["driver_id"] == expected["driver_id"]
    assert body["status"] == expected["status"]


def test_customer_can_retrieve_own_delivery(
    retrieval_api,
    delivery_data,
    customer_headers,
):
    """
    Verify that customers can retrieve delivery
    information for their own orders.
    """

    expected = delivery_data[1]

    response = retrieval_api.get(
        f"/deliveries/{expected['id']}",
        headers=customer_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == expected["id"]


def test_owner_can_retrieve_restaurant_delivery(
    retrieval_api,
    delivery_data,
    owner_headers,
):
    """
    Verify that restaurant owners may retrieve
    deliveries associated with their restaurants.
    """

    expected = delivery_data[1]

    response = retrieval_api.get(
        f"/deliveries/{expected['id']}",
        headers=owner_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == expected["id"]


def test_delivery_retrieval_response_fields(
    retrieval_api,
    delivery_data,
    customer_headers,
):
    """
    Verify that individual delivery responses expose
    only the supported public delivery fields.
    """

    response = retrieval_api.get(
        f"/deliveries/{delivery_data[1]['id']}",
        headers=customer_headers,
    )

    assert response.status_code == 200

    assert set(response.json()) == {
        "id",
        "order_id",
        "driver_id",
        "status",
        "created_at",
        "updated_at",
        "delivered_at",
    }


def test_delivery_retrieval_not_found(
    retrieval_api,
    admin_headers,
):
    """
    Verify that retrieving a nonexistent delivery
    produces an HTTP 404 response.
    """

    response = retrieval_api.get(
        "/deliveries/missing-delivery",
        headers=admin_headers,
    )

    assert response.status_code == 404

    assert response.json()["detail"] == (
        "Delivery not found"
    )


# ============================================================
# Individual Delivery Ownership
# ============================================================

def test_customer_cannot_retrieve_other_customer_delivery(
    retrieval_api,
    delivery_data,
    customer_headers,
):
    """
    Verify that customers cannot access deliveries
    associated with another customer's order.
    """

    response = retrieval_api.get(
        f"/deliveries/{delivery_data[2]['id']}",
        headers=customer_headers,
    )

    assert response.status_code == 403


def test_owner_cannot_retrieve_other_restaurant_delivery(
    retrieval_api,
    delivery_data,
    owner_headers,
):
    """
    Verify that restaurant owners cannot retrieve
    deliveries associated with another restaurant.
    """

    response = retrieval_api.get(
        f"/deliveries/{delivery_data[2]['id']}",
        headers=owner_headers,
    )

    assert response.status_code == 403


# ============================================================
# Order Delivery Retrieval
# ============================================================

def test_admin_can_retrieve_order_deliveries(
    retrieval_api,
    admin_headers,
):
    """
    Verify that administrators may retrieve an
    order's associated delivery collection.
    """

    response = retrieval_api.get(
        "/orders/order-1/deliveries",
        headers=admin_headers,
    )

    assert response.status_code == 200

    body = response.json()

    assert len(body) == 2

    assert all(
        delivery["order_id"] == "order-1"
        for delivery in body
    )


def test_customer_can_retrieve_own_order_deliveries(
    retrieval_api,
    customer_headers,
):
    """
    Verify that customers may retrieve delivery
    information for orders that they own.
    """

    response = retrieval_api.get(
        "/orders/order-1/deliveries",
        headers=customer_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_owner_can_retrieve_restaurant_order_deliveries(
    retrieval_api,
    owner_headers,
):
    """
    Verify that restaurant owners may retrieve delivery
    collections for orders belonging to their restaurant.
    """

    response = retrieval_api.get(
        "/orders/order-1/deliveries",
        headers=owner_headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_order_delivery_retrieval_includes_history(
    retrieval_api,
    customer_headers,
):
    """
    Verify that order delivery responses contain
    both active and historical delivery records.
    """

    response = retrieval_api.get(
        "/orders/order-1/deliveries",
        headers=customer_headers,
    )

    assert response.status_code == 200

    assert {
        delivery["status"]
        for delivery in response.json()
    } == {
        "cancelled",
        "assigned",
    }


def test_order_without_deliveries_returns_empty_collection(
    delivery_api,
    customer_headers,
):
    """
    Verify that an existing accessible order without
    deliveries returns HTTP 200 with an empty list.
    """

    response = delivery_api.get(
        "/orders/order-1/deliveries",
        headers=customer_headers,
    )

    assert response.status_code == 200
    assert response.json() == []


def test_order_delivery_retrieval_order_not_found(
    retrieval_api,
    admin_headers,
):
    """
    Verify that a nonexistent order returns HTTP 404
    rather than an empty delivery collection.
    """

    response = retrieval_api.get(
        "/orders/missing-order/deliveries",
        headers=admin_headers,
    )

    assert response.status_code == 404

    assert response.json()["detail"] == (
        "Order not found"
    )


def test_order_delivery_retrieval_sorted_newest_first(
    retrieval_api,
    delivery_data,
    admin_headers,
):
    """
    Verify that delivery collections are returned
    chronologically from newest to oldest.
    """

    older = {
        **delivery_data[0],
        "created_at": "2026-01-01T10:00:00Z",
        "updated_at": "2026-01-01T10:30:00Z",
    }

    newer = {
        **delivery_data[1],
        "created_at": "2026-01-02T10:00:00Z",
        "updated_at": "2026-01-02T10:30:00Z",
    }

    save_deliveries([
        older,
        newer,
    ])

    response = retrieval_api.get(
        "/orders/order-1/deliveries",
        headers=admin_headers,
    )

    assert response.status_code == 200

    assert [
        delivery["id"]
        for delivery in response.json()
    ] == [
        newer["id"],
        older["id"],
    ]


# ============================================================
# Order Delivery Ownership
# ============================================================

def test_customer_cannot_retrieve_other_order_deliveries(
    retrieval_api,
    customer_headers,
):
    """
    Verify that customers cannot retrieve delivery
    collections associated with another customer's order.
    """

    response = retrieval_api.get(
        "/orders/order-2/deliveries",
        headers=customer_headers,
    )

    assert response.status_code == 403


def test_owner_cannot_retrieve_other_order_deliveries(
    retrieval_api,
    owner_headers,
):
    """
    Verify that restaurant owners cannot retrieve
    delivery collections for unrelated restaurants.
    """

    response = retrieval_api.get(
        "/orders/order-2/deliveries",
        headers=owner_headers,
    )

    assert response.status_code == 403


# ============================================================
# Delivery Retrieval Authentication
# ============================================================

@pytest.mark.parametrize(
    "endpoint",
    [
        "/deliveries/delivery-2",
        "/orders/order-1/deliveries",
    ],
)
def test_delivery_retrieval_requires_authentication(
    retrieval_api,
    endpoint,
):
    """
    Verify that all delivery retrieval endpoints
    require authentication.
    """

    response = retrieval_api.get(endpoint)

    assert response.status_code == 401


@pytest.mark.parametrize(
    "endpoint",
    [
        "/deliveries/delivery-2",
        "/orders/order-1/deliveries",
    ],
)
def test_delivery_retrieval_rejects_invalid_token(
    retrieval_api,
    endpoint,
):
    """
    Verify that invalid bearer tokens cannot be used
    to retrieve delivery information.
    """

    response = retrieval_api.get(
        endpoint,
        headers={
            "Authorization": "Bearer invalid-token",
        },
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "endpoint",
    [
        "/deliveries/delivery-2",
        "/orders/order-1/deliveries",
    ],
)
def test_delivery_retrieval_rejects_nonexistent_account(
    retrieval_api,
    auth_headers,
    endpoint,
):
    """
    Verify that signed tokens associated with nonexistent
    accounts cannot access delivery information.
    """

    response = retrieval_api.get(
        endpoint,
        headers=auth_headers(
            "missing-account",
            role="customer",
        ),
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "endpoint",
    [
        "/deliveries/delivery-2",
        "/orders/order-1/deliveries",
    ],
)
@pytest.mark.parametrize(
    "role",
    [
        "customer",
        "restaurant_owner",
        "admin",
    ],
)
def test_delivery_retrieval_rejects_inactive_account(
    retrieval_api,
    add_account,
    auth_headers,
    endpoint,
    role,
):
    """
    Verify that inactive accounts cannot access either
    delivery retrieval endpoint.
    """

    account = add_account(
        account_id="inactive-account",
        role=role,
        active=False,
    )

    response = retrieval_api.get(
        endpoint,
        headers=auth_headers(
            account["id"],
            role=role,
        ),
    )

    assert response.status_code == 403


@pytest.mark.parametrize(
    "endpoint",
    [
        "/deliveries/delivery-2",
        "/orders/order-1/deliveries",
    ],
)
def test_driver_cannot_access_delivery_retrieval(
    retrieval_api,
    driver_accounts,
    auth_headers,
    endpoint,
):
    """
    Verify that drivers cannot access customer and
    staff delivery retrieval endpoints.

    Driver-facing retrieval functionality is outside
    the currently supported authorization requirements.
    """

    response = retrieval_api.get(
        endpoint,
        headers=auth_headers(
            driver_accounts["active"]["id"],
            role="driver",
        ),
    )

    assert response.status_code == 403


# ============================================================
# Delivery Retrieval Persistence
# ============================================================

@pytest.mark.parametrize(
    "endpoint",
    [
        "/deliveries/delivery-2",
        "/orders/order-1/deliveries",
    ],
)
def test_delivery_retrieval_preserves_persistent_records(
    retrieval_api,
    admin_headers,
    endpoint,
):
    """
    Verify that neither delivery retrieval endpoint
    modifies persistent delivery records.
    """

    before = load_deliveries()

    response = retrieval_api.get(
        endpoint,
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert load_deliveries() == before


# ============================================================
# Delivery Status Update Requests
# ============================================================

def test_dispatch_delivery_endpoint(
    progression_api,
    delivery_service_storage,
    admin_headers,
):
    """
    Verify that administrators can dispatch an
    assigned delivery through the status update API.
    """

    client, delivery = progression_api

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": "out_for_delivery",
        },
        headers=admin_headers,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["id"] == delivery["id"]
    assert body["status"] == "out_for_delivery"
    assert body["driver_id"] == delivery["driver_id"]
    assert body["delivered_at"] is None

    stored = load_delivery_by_id(
        delivery["id"]
    )

    assert stored["status"] == "out_for_delivery"

    order = load_order_by_id(
        delivery["order_id"],
        path=delivery_service_storage,
    )

    assert order["status"] == "out_for_delivery"


def test_complete_delivery_endpoint(
    dispatched_api,
    delivery_service_storage,
    admin_headers,
):
    """
    Verify that authorized delivery completion
    synchronizes the associated order status.
    """

    client, delivery = dispatched_api

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": "delivered",
        },
        headers=admin_headers,
    )

    assert response.status_code == 200

    body = response.json()

    assert body["status"] == "delivered"
    assert body["delivered_at"] is not None

    delivered_at = datetime.fromisoformat(
        body["delivered_at"].replace("Z", "+00:00")
    )

    assert delivered_at.utcoffset() == timedelta(0)

    assert body["delivered_at"] == body["updated_at"]

    assert load_delivery_by_id(
        delivery["id"]
    )["status"] == "delivered"

    order = load_order_by_id(
        delivery["order_id"],
        path=delivery_service_storage,
    )

    assert order["status"] == "delivered"


def test_cancel_delivery_endpoint(
    progression_api,
    delivery_service_storage,
    admin_headers,
):
    """
    Verify that cancelling a delivery does not
    modify the associated order.
    """

    client, delivery = progression_api

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": "cancelled",
        },
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"

    assert load_delivery_by_id(
        delivery["id"]
    )["status"] == "cancelled"

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_owner_can_update_delivery_status(
    progression_api,
    owner_headers,
):
    """
    Verify that restaurant owners may update
    deliveries belonging to their restaurants.
    """

    client, delivery = progression_api

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": "out_for_delivery",
        },
        headers=owner_headers,
    )

    assert response.status_code == 200

    assert response.json()["status"] == (
        "out_for_delivery"
    )


# ============================================================
# Delivery Status Request Validation
# ============================================================

@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"status": None},
        {"status": ""},
        {"status": "unknown"},
        {"status": "OUT_FOR_DELIVERY"},
        {"status": 123},
        {
            "status": "out_for_delivery",
            "driver_id": "replacement-driver",
        },
        {
            "status": "delivered",
            "delivered_at": "2026-12-04T12:00:00Z",
        },
        {
            "status": "cancelled",
            "order_id": "replacement-order",
        },
    ],
)
def test_status_update_rejects_invalid_request(
    progression_api,
    delivery_service_storage,
    admin_headers,
    payload,
):
    """
    Verify that malformed requests and attempts
    to modify unsupported fields are rejected.
    """

    client, delivery = progression_api

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json=payload,
        headers=admin_headers,
    )

    assert response.status_code == 422

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


@pytest.mark.parametrize(
    "new_status",
    [
        "pending",
        "assigned",
        "delivered",
    ],
)
def test_status_update_rejects_invalid_transition(
    progression_api,
    admin_headers,
    new_status,
):
    """
    Verify that valid status values representing
    prohibited transitions produce HTTP 400.
    """

    client, delivery = progression_api

    before = load_deliveries()

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": new_status,
        },
        headers=admin_headers,
    )

    assert response.status_code == 400
    assert load_deliveries() == before


def test_status_update_cannot_replace_driver_assignment(
    authenticated_api_client,
    pending_delivery,
    admin_headers,
):
    """
    Verify that general status updates cannot
    bypass the dedicated driver assignment endpoint.
    """

    response = authenticated_api_client.patch(
        f"/deliveries/{pending_delivery['id']}",
        json={
            "status": "assigned",
        },
        headers=admin_headers,
    )

    assert response.status_code == 400

    assert load_delivery_by_id(
        pending_delivery["id"]
    )["status"] == "pending"


def test_dispatch_endpoint_requires_ready_order(
    progression_api,
    set_order_status,
    admin_headers,
):
    """
    Verify that dispatching an order that is still
    being prepared produces HTTP 400.
    """

    client, delivery = progression_api

    set_order_status(
        delivery["order_id"],
        "preparing",
    )

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": "out_for_delivery",
        },
        headers=admin_headers,
    )

    assert response.status_code == 400

    assert load_delivery_by_id(
        delivery["id"]
    )["status"] == "assigned"


def test_status_update_delivery_not_found(
    progression_api,
    admin_headers,
):
    """
    Verify that updating a nonexistent delivery
    produces HTTP 404.
    """

    client, _ = progression_api

    response = client.patch(
        "/deliveries/missing-delivery",
        json={
            "status": "cancelled",
        },
        headers=admin_headers,
    )

    assert response.status_code == 404

    assert response.json()["detail"] == (
        "Delivery not found"
    )


def test_dispatched_delivery_cannot_be_cancelled(
    dispatched_api,
    admin_headers,
):
    """
    Verify that dispatched deliveries cannot be
    cancelled through the status update endpoint.
    """

    client, delivery = dispatched_api

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": "cancelled",
        },
        headers=admin_headers,
    )

    assert response.status_code == 400

    assert load_delivery_by_id(
        delivery["id"]
    )["status"] == "out_for_delivery"


# ============================================================
# Driver Dispatch Conflicts
# ============================================================

def test_dispatch_endpoint_rejects_busy_driver(
    dispatched_api,
    set_order_status,
    delivery_service_storage,
    admin_headers,
):
    """
    Verify that dispatching a second delivery for
    a busy driver produces HTTP 409.

    Unsuccessful dispatch must preserve both
    associated resources.
    """

    client, first = dispatched_api

    set_order_status(
        "order-2",
        "ready",
    )

    creation = client.post(
        "/deliveries",
        json={
            "order_id": "order-2",
        },
        headers=admin_headers,
    )

    assert creation.status_code == 201

    second = creation.json()

    assignment = client.patch(
        f"/deliveries/{second['id']}/driver",
        json={
            "driver_id": first["driver_id"],
        },
        headers=admin_headers,
    )

    assert assignment.status_code == 200

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    response = client.patch(
        f"/deliveries/{second['id']}",
        json={
            "status": "out_for_delivery",
        },
        headers=admin_headers,
    )

    assert response.status_code == 409

    assert response.json()["detail"] == (
        "Driver already has a delivery out for delivery"
    )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


# ============================================================
# Status Update Authentication
# ============================================================

def test_status_update_requires_authentication(
    progression_api,
):
    """
    Verify that delivery status updates require
    valid authentication credentials.
    """

    client, delivery = progression_api

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": "cancelled",
        },
    )

    assert response.status_code == 401


def test_status_update_rejects_invalid_token(
    progression_api,
):
    """
    Verify that invalid bearer tokens cannot
    authorize delivery status updates.
    """

    client, delivery = progression_api

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": "cancelled",
        },
        headers={
            "Authorization": "Bearer invalid-token",
        },
    )

    assert response.status_code == 401


def test_status_update_rejects_nonexistent_account(
    progression_api,
    auth_headers,
):
    """
    Verify that signed tokens associated with missing
    accounts cannot authorize status updates.
    """

    client, delivery = progression_api

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": "cancelled",
        },
        headers=auth_headers(
            "missing-account",
            role="admin",
        ),
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "role",
    [
        "admin",
        "restaurant_owner",
    ],
)
def test_status_update_rejects_inactive_staff(
    progression_api,
    add_account,
    auth_headers,
    role,
):
    """
    Verify that inactive staff accounts cannot
    modify delivery statuses.
    """

    client, delivery = progression_api

    account = add_account(
        account_id="inactive-status-staff",
        email="inactive-status-staff@example.com",
        password="TestPassword123!",
        name="Inactive Staff",
        role=role,
        active=False,
    )

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": "cancelled",
        },
        headers=auth_headers(
            account["id"],
            role=role,
        ),
    )

    assert response.status_code == 403


# ============================================================
# Status Update Authorization and Ownership
# ============================================================

def test_customer_cannot_update_own_delivery_status(
    progression_api,
    delivery_service_storage,
    customer_headers,
):
    """
    Verify that delivery retrieval permission does
    not grant customers status modification permission.
    """

    client, delivery = progression_api

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": "cancelled",
        },
        headers=customer_headers,
    )

    assert response.status_code == 403

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_driver_cannot_update_delivery_status(
    progression_api,
    auth_headers,
):
    """
    Verify that drivers cannot use the currently
    supported staff status update endpoint.
    """

    client, delivery = progression_api

    response = client.patch(
        f"/deliveries/{delivery['id']}",
        json={
            "status": "out_for_delivery",
        },
        headers=auth_headers(
            delivery["driver_id"],
            role="driver",
        ),
    )

    assert response.status_code == 403


def test_owner_cannot_update_unrelated_delivery(
    retrieval_api,
    owner_headers,
):
    """
    Verify that restaurant ownership is enforced
    when updating delivery statuses.
    """

    before = load_deliveries()

    # Delivery 4 belongs to Order 3, which is
    # associated with a restaurant not owned
    # by the authenticated restaurant owner.
    response = retrieval_api.patch(
        "/deliveries/delivery-4",
        json={
            "status": "cancelled",
        },
        headers=owner_headers,
    )

    assert response.status_code == 403
    assert load_deliveries() == before


# ============================================================
# Complete Delivery Lifecycle Integration
# ============================================================

def test_complete_delivery_lifecycle(
    delivery_api,
    driver_accounts,
    delivery_service_storage,
    admin_headers,
    customer_headers,
):
    """
    Verify the complete delivery lifecycle through
    the public API.

    The lifecycle includes:
        - Delivery creation.
        - Customer retrieval of a pending delivery.
        - Driver assignment.
        - Delivery dispatch.
        - Order status synchronization.
        - Delivery completion.
        - Customer retrieval of the completed delivery.
        - Historical order delivery retrieval.
    """

    # --------------------------------------------------------
    # Delivery Creation
    # --------------------------------------------------------

    creation = delivery_api.post(
        "/deliveries",
        json={
            "order_id": "order-1",
        },
        headers=admin_headers,
    )

    assert creation.status_code == 201

    created = creation.json()

    delivery_id = created["id"]

    endpoint = f"/deliveries/{delivery_id}"

    assert created["status"] == "pending"
    assert created["driver_id"] is None
    assert created["delivered_at"] is None

    order = load_order_by_id(
        "order-1",
        path=delivery_service_storage,
    )

    assert order["status"] == "ready"

    # --------------------------------------------------------
    # Initial Customer Retrieval
    # --------------------------------------------------------

    retrieval = delivery_api.get(
        endpoint,
        headers=customer_headers,
    )

    assert retrieval.status_code == 200
    assert retrieval.json()["status"] == "pending"

    # --------------------------------------------------------
    # Driver Assignment
    # --------------------------------------------------------

    driver_id = driver_accounts["active"]["id"]

    assignment = delivery_api.patch(
        f"{endpoint}/driver",
        json={
            "driver_id": driver_id,
        },
        headers=admin_headers,
    )

    assert assignment.status_code == 200

    assigned = assignment.json()

    assert assigned["status"] == "assigned"
    assert assigned["driver_id"] == driver_id

    order = load_order_by_id(
        "order-1",
        path=delivery_service_storage,
    )

    assert order["status"] == "ready"

    retrieval = delivery_api.get(
        endpoint,
        headers=customer_headers,
    )

    assert retrieval.status_code == 200
    assert retrieval.json()["status"] == "assigned"

    # --------------------------------------------------------
    # Delivery Dispatch
    # --------------------------------------------------------

    dispatch = delivery_api.patch(
        endpoint,
        json={
            "status": "out_for_delivery",
        },
        headers=admin_headers,
    )

    assert dispatch.status_code == 200

    dispatched = dispatch.json()

    assert dispatched["status"] == "out_for_delivery"
    assert dispatched["driver_id"] == driver_id
    assert dispatched["delivered_at"] is None

    order = load_order_by_id(
        "order-1",
        path=delivery_service_storage,
    )

    assert order["status"] == "out_for_delivery"

    retrieval = delivery_api.get(
        endpoint,
        headers=customer_headers,
    )

    assert retrieval.status_code == 200

    assert retrieval.json()["status"] == (
        "out_for_delivery"
    )

    # --------------------------------------------------------
    # Delivery Completion
    # --------------------------------------------------------

    completion = delivery_api.patch(
        endpoint,
        json={
            "status": "delivered",
        },
        headers=admin_headers,
    )

    assert completion.status_code == 200

    completed = completion.json()

    assert completed["status"] == "delivered"
    assert completed["driver_id"] == driver_id
    assert completed["delivered_at"] is not None

    order = load_order_by_id(
        "order-1",
        path=delivery_service_storage,
    )

    assert order["status"] == "delivered"

    # --------------------------------------------------------
    # Final Customer Retrieval
    # --------------------------------------------------------

    retrieval = delivery_api.get(
        endpoint,
        headers=customer_headers,
    )

    assert retrieval.status_code == 200
    assert retrieval.json() == completed

    history = delivery_api.get(
        "/orders/order-1/deliveries",
        headers=customer_headers,
    )

    assert history.status_code == 200

    assert history.json() == [
        completed,
    ]

    # --------------------------------------------------------
    # Persistent Record Verification
    # --------------------------------------------------------

    stored = load_delivery_by_id(
        delivery_id
    )

    assert stored["status"] == "delivered"
    assert stored["driver_id"] == driver_id

    assert stored["created_at"] is not None
    assert stored["delivered_at"] is not None

    # The lifecycle must modify the original record
    # rather than create a new delivery for each stage.
    assert len(load_deliveries()) == 1
