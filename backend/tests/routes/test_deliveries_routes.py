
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

Tests exercise FastAPI routes, authentication dependencies,
delivery services, and repositories using isolated storage.
"""


import pytest

from app.repositories.delivery_repository import (
    load_deliveries,
    load_delivery_by_id,
    save_deliveries,
)


# ============================================================
# Isolated Delivery API Storage
# ============================================================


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