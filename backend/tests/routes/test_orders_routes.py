
"""
Tests for the customer order API routes.

These tests verify:
    - Retrieving individual orders.
    - Handling nonexistent order identifiers.
    - Retrieving customer order histories.
    - Returning only orders associated with the requested customer.
    - Handling customers without recorded orders.
    - Preventing access to another customer's orders.
    - Restricting order retrieval to the customer role.
    - Rejecting unauthenticated requests.
    - Cancelling orders, and rejecting cancellations that are
      not allowed.

The actual order service and repository functions are used
with temporary JSON storage.

Authentication dependencies are overridden where appropriate
to test order-specific authorization independently of
access token validation.

Authentication overrides are restored automatically after
each test to prevent test state from affecting subsequent
requests.
"""


import json

import pytest

from app.core.order_status import ORDER_STATUSES


# ============================================================
# Order Test Client
# ============================================================



@pytest.fixture
def order_routes_client(
    api_client,
    populated_order_storage,
    isolated_restaurant_storage,
):
    """
    Provide a FastAPI test client using isolated order storage.

    Shared fixtures populate temporary order storage and
    redirect the repository references used by the service.

    Authentication is configured separately so the client
    can support authenticated and unauthenticated requests.
    """

    return api_client




# ============================================================
# Authentication Test Utilities
# ============================================================


@pytest.fixture
def order_client_factory(
    order_routes_client,
    override_user,
):
    """
    Provide a factory for authenticated order test clients.

    Authentication is configured using the shared
    authentication override utility.
    """

    def create_client(
        user_id="customer-1",
        role="customer",
        active=True,
    ):
        """
        Simulate an authenticated account and return
        the configured order test client.
        """

        override_user(
            user_id=user_id,
            role=role,
            active=active,
        )

        return order_routes_client

    return create_client



@pytest.fixture
def customer_client(order_client_factory):
    """
    Provide a client authenticated as Customer 1.

    This fixture is used for ordinary order retrieval
    and customer ownership authorization tests.
    """

    return order_client_factory()


# ============================================================
# Individual Order Retrieval
# ============================================================

def test_get_order_returns_existing_order(
    customer_client,
    order_data,
):
    """
    Verify that customers can retrieve their own orders.

    The requested order belongs to the authenticated customer.

    The endpoint should return HTTP 200 and the complete
    stored order record.
    """

    response = customer_client.get("/orders/order-1")

    assert response.status_code == 200
    assert response.json() == order_data[0]


def test_get_order_returns_404_for_missing_order(
    customer_client,
):
    """
    Verify that requesting a nonexistent order returns HTTP 404.

    The order service should identify the missing record,
    and the route should translate the resulting exception
    into a descriptive HTTP response.
    """

    response = customer_client.get(
        "/orders/nonexistent-order"
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Order not found"
    }


# ============================================================
# Individual Order Authorization
# ============================================================

def test_customer_cannot_access_another_customers_order(
    customer_client,
):
    """
    Verify that customers cannot retrieve another customer's order.

    Order 2 belongs to Customer 2, while the authenticated
    user is Customer 1.

    The endpoint must reject the request with HTTP 403.
    """

    response = customer_client.get("/orders/order-2")

    assert response.status_code == 403


def test_non_customer_cannot_access_order(
    order_client_factory,
):
    """
    Verify that individual order retrieval requires the
    customer role.

    An authenticated restaurant owner must not gain access
    to customer orders through this endpoint.
    """

    client = order_client_factory(
        user_id="owner-1",
        role="restaurant_owner",
    )

    response = client.get("/orders/order-1")

    assert response.status_code == 403


# ============================================================
# Customer Order History Retrieval
# ============================================================

def test_get_customer_orders_returns_own_history(
    customer_client,
):
    """
    Verify that customers can retrieve their own order history.

    The endpoint should return HTTP 200 and a JSON array
    containing only orders associated with the authenticated
    customer.

    Customer 1 has two orders in the sample data.
    Orders associated with Customer 2 must be excluded.
    """

    response = customer_client.get(
        "/customers/customer-1/orders"
    )

    assert response.status_code == 200

    orders = response.json()

    assert isinstance(orders, list)
    assert len(orders) == 2

    # Verify that both expected orders are returned and
    # that no unrelated order is included.
    assert {
        order["id"]
        for order in orders
    } == {"order-1", "order-3"}

    assert all(
        order["customer_id"] == "customer-1"
        for order in orders
    )


def test_get_customer_orders_returns_empty_history(
    order_client_factory,
):
    """
    Verify that customers without orders receive an empty list.

    Customer 3 has no associated orders in temporary storage,
    although other customers have existing orders.

    An empty order history is a valid result and should
    produce HTTP 200 rather than HTTP 404.
    """

    client = order_client_factory(
        user_id="customer-3",
    )

    response = client.get(
        "/customers/customer-3/orders"
    )

    assert response.status_code == 200
    assert response.json() == []


# ============================================================
# Customer Order History Authorization
# ============================================================

def test_customer_cannot_access_other_history(
    customer_client,
):
    """
    Verify that customers cannot retrieve another customer's
    order history.

    The requested customer identifier differs from the
    authenticated user's identifier.

    The route must reject the request before returning
    another customer's order records.
    """

    response = customer_client.get(
        "/customers/customer-2/orders"
    )

    assert response.status_code == 403


def test_non_customer_cannot_access_order_history(
    order_client_factory,
):
    """
    Verify that customer order histories require the
    customer role.

    A restaurant owner must not gain access to a customer's
    order history through this endpoint.
    """

    client = order_client_factory(
        user_id="owner-1",
        role="restaurant_owner",
    )

    response = client.get(
        "/customers/customer-1/orders"
    )

    assert response.status_code == 403


# ============================================================
# Unauthenticated Order Requests
# ============================================================

@pytest.mark.parametrize(
    "endpoint",
    [
        "/orders/order-1",
        "/customers/customer-1/orders",
    ],
)
def test_order_endpoints_require_authentication(
    order_routes_client,
    endpoint,
):
    """
    Verify that order endpoints reject unauthenticated requests.

    Both individual order retrieval and customer order
    history retrieval require authentication.

    No authentication override or bearer token is supplied,
    so each request should return HTTP 401.
    """

    response = order_routes_client.get(endpoint)

    assert response.status_code == 401


# ============================================================
# Order Status Retrieval
# ============================================================

def write_orders(storage, orders):
    """
    Replace the contents of the isolated order storage file.
    """

    storage.write_text(json.dumps(orders), encoding="utf-8")


def make_status_order(status=None):
    """
    Build an order owned by Customer 1, with an optional status.

    When no status is given, the field is left out, which
    represents an order saved before statuses existed.
    """

    order = {
        "id": "order-1",
        "customer_id": "customer-1",
        "restaurant_id": 1,
        "items": [],
        "subtotal": 0.0,
        "total": 0.0,
    }

    if status is not None:
        order["status"] = status

    return order


def test_get_order_status_returns_id_and_status(
    customer_client,
):
    """
    Verify that the status endpoint returns the order's id
    and its current status.
    """

    response = customer_client.get("/orders/order-1/status")

    assert response.status_code == 200
    assert response.json() == {
        "id": "order-1",
        "status": "placed",
    }


@pytest.mark.parametrize("status", ORDER_STATUSES)
def test_get_order_status_returns_each_supported_status(
    customer_client,
    populated_order_storage,
    status,
):
    """
    Verify that every supported status is reported correctly.
    """

    write_orders(
        populated_order_storage,
        [make_status_order(status)],
    )

    response = customer_client.get("/orders/order-1/status")

    assert response.status_code == 200
    assert response.json()["status"] == status


def test_get_order_status_defaults_to_placed_when_missing(
    customer_client,
    populated_order_storage,
):
    """
    Verify that an order saved without a status reports placed.
    """

    write_orders(
        populated_order_storage,
        [make_status_order()],
    )

    response = customer_client.get("/orders/order-1/status")

    assert response.status_code == 200
    assert response.json()["status"] == "placed"


def test_get_order_status_returns_404_for_missing_order(
    customer_client,
):
    """
    Verify that an unknown order returns HTTP 404.
    """

    response = customer_client.get("/orders/missing-order/status")

    assert response.status_code == 404


def test_get_order_status_response_has_only_id_and_status(
    customer_client,
):
    """
    Verify that no other order details are returned.

    In particular, the customer identifier must not appear
    in the response.
    """

    response = customer_client.get("/orders/order-1/status")

    assert set(response.json()) == {"id", "status"}


def test_get_order_status_does_not_modify_storage(
    customer_client,
    populated_order_storage,
):
    """
    Verify that reading a status leaves the stored data unchanged.
    """

    write_orders(
        populated_order_storage,
        [make_status_order()],
    )
    before = populated_order_storage.read_text(encoding="utf-8")

    customer_client.get("/orders/order-1/status")

    after = populated_order_storage.read_text(encoding="utf-8")

    assert after == before


# ============================================================
# Order Status Authorization
# ============================================================

def test_order_status_requires_authentication(
    order_routes_client,
):
    """
    Verify that an unauthenticated request returns HTTP 401.

    No authentication override or bearer token is supplied.
    """

    response = order_routes_client.get("/orders/order-1/status")

    assert response.status_code == 401


def test_order_status_rejects_invalid_token(
    order_routes_client,
):
    """
    Verify that an invalid bearer token returns HTTP 401.
    """

    response = order_routes_client.get(
        "/orders/order-1/status",
        headers={"Authorization": "Bearer not-a-real-token"},
    )

    assert response.status_code == 401


def test_customer_cannot_view_another_customers_order_status(
    customer_client,
):
    """
    Verify that a customer cannot see another customer's status.

    Order 2 belongs to Customer 2, while the authenticated
    user is Customer 1.
    """

    response = customer_client.get("/orders/order-2/status")

    assert response.status_code == 403


@pytest.mark.parametrize("role", ["restaurant_owner", "admin"])
def test_non_customer_cannot_view_order_status(
    order_client_factory,
    role,
):
    """
    Verify that the status endpoint requires the customer role.
    """

    client = order_client_factory(
        user_id="staff-1",
        role=role,
    )

    response = client.get("/orders/order-1/status")

    assert response.status_code == 403


def test_forbidden_status_response_does_not_leak_the_status(
    customer_client,
):
    """
    Verify that a rejected request reveals nothing about the order.
    """

    response = customer_client.get("/orders/order-2/status")

    assert "status" not in response.json()


# ============================================================
# Order Status Updates (Staff)
# ============================================================

@pytest.fixture
def owner_client(order_client_factory):
    """
    Provide a client authenticated as owner1.

    owner1 owns restaurant 1, so they manage order-1.
    """

    return order_client_factory(
        user_id="owner1",
        role="restaurant_owner",
    )


def read_orders(storage):
    return json.loads(storage.read_text(encoding="utf-8"))


def patch_status(client, order_id, status):
    return client.patch(
        f"/orders/{order_id}/status",
        json={"status": status},
    )


def test_owner_can_update_status_of_their_restaurants_order(
    owner_client,
    populated_order_storage,
):
    response = patch_status(owner_client, "order-1", "confirmed")

    assert response.status_code == 200
    assert response.json() == {"id": "order-1", "status": "confirmed"}
    assert read_orders(populated_order_storage)[0]["status"] == "confirmed"


def test_admin_can_update_any_order(
    order_client_factory,
    populated_order_storage,
):
    admin = order_client_factory(user_id="admin-1", role="admin")

    response = patch_status(admin, "order-2", "confirmed")

    assert response.status_code == 200
    assert response.json()["status"] == "confirmed"


def test_owner_can_move_an_order_through_every_step(
    owner_client,
    populated_order_storage,
):
    for status in (
        "confirmed",
        "preparing",
        "ready",
        "out_for_delivery",
        "delivered",
    ):
        response = patch_status(owner_client, "order-1", status)

        assert response.status_code == 200
        assert response.json()["status"] == status


def test_status_update_response_has_only_id_and_status(owner_client):
    response = patch_status(owner_client, "order-1", "confirmed")

    assert set(response.json()) == {"id", "status"}


def test_status_update_changes_nothing_else(
    owner_client,
    populated_order_storage,
    order_data,
):
    patch_status(owner_client, "order-1", "confirmed")

    stored = read_orders(populated_order_storage)

    assert stored[0] == {**order_data[0], "status": "confirmed"}
    assert stored[1:] == order_data[1:]


# ---------------- invalid changes ----------------

@pytest.mark.parametrize(
    "new_status",
    ["preparing", "ready", "out_for_delivery", "delivered", "placed"],
)
def test_skipping_a_step_returns_409(
    owner_client,
    populated_order_storage,
    new_status,
):
    before = populated_order_storage.read_text(encoding="utf-8")

    response = patch_status(owner_client, "order-1", new_status)

    assert response.status_code == 409
    assert populated_order_storage.read_text(encoding="utf-8") == before


def test_conflict_response_explains_the_problem(owner_client):
    response = patch_status(owner_client, "order-1", "delivered")

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Cannot change an order from placed to delivered"
    )


def test_going_backwards_returns_409(
    owner_client,
    populated_order_storage,
):
    patch_status(owner_client, "order-1", "confirmed")
    patch_status(owner_client, "order-1", "preparing")

    response = patch_status(owner_client, "order-1", "confirmed")

    assert response.status_code == 409
    assert read_orders(populated_order_storage)[0]["status"] == "preparing"


@pytest.mark.parametrize("final_status", ["delivered", "cancelled"])
def test_final_orders_cannot_be_changed(
    owner_client,
    populated_order_storage,
    final_status,
):
    write_orders(
        populated_order_storage,
        [make_status_order(final_status)],
    )

    response = patch_status(owner_client, "order-1", "confirmed")

    assert response.status_code == 409
    assert read_orders(populated_order_storage)[0]["status"] == final_status


def test_status_update_returns_404_for_missing_order(owner_client):
    response = patch_status(owner_client, "missing-order", "confirmed")

    assert response.status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"status": "banana"},
        {"status": "Confirmed"},
        {"status": ""},
        {"status": None},
        {},
        {"status": "confirmed", "customer_id": "someone-else"},
    ],
)
def test_bad_status_requests_return_422(
    owner_client,
    populated_order_storage,
    body,
):
    before = populated_order_storage.read_text(encoding="utf-8")

    response = owner_client.patch("/orders/order-1/status", json=body)

    assert response.status_code == 422
    assert populated_order_storage.read_text(encoding="utf-8") == before


# ---------------- authorization ----------------

def test_status_update_requires_authentication(order_routes_client):
    response = patch_status(order_routes_client, "order-1", "confirmed")

    assert response.status_code == 401


def test_customer_cannot_update_order_status(
    customer_client,
    populated_order_storage,
):
    before = populated_order_storage.read_text(encoding="utf-8")

    response = patch_status(customer_client, "order-1", "confirmed")

    assert response.status_code == 403
    assert populated_order_storage.read_text(encoding="utf-8") == before


def test_owner_cannot_update_another_restaurants_order(
    owner_client,
    populated_order_storage,
):
    before = populated_order_storage.read_text(encoding="utf-8")

    # order-2 belongs to restaurant 2, which owner2 owns.
    response = patch_status(owner_client, "order-2", "confirmed")

    assert response.status_code == 403
    assert populated_order_storage.read_text(encoding="utf-8") == before


def test_other_owner_is_allowed_for_their_own_restaurant(
    order_client_factory,
    populated_order_storage,
):
    owner2 = order_client_factory(
        user_id="owner2",
        role="restaurant_owner",
    )

    response = patch_status(owner2, "order-2", "confirmed")

    assert response.status_code == 200


# ============================================================
# Restaurant Order Retrieval (Staff)
# ============================================================

def test_owner_sees_their_restaurants_orders(
    owner_client,
    order_data,
):
    response = owner_client.get("/restaurants/1/orders")

    assert response.status_code == 200
    assert response.json() == [order_data[0]]


def test_restaurant_orders_only_include_that_restaurant(
    order_client_factory,
    order_data,
):
    owner2 = order_client_factory(
        user_id="owner2",
        role="restaurant_owner",
    )

    response = owner2.get("/restaurants/2/orders")

    assert response.status_code == 200
    assert [o["id"] for o in response.json()] == ["order-2", "order-3"]


def test_admin_can_see_any_restaurants_orders(order_client_factory):
    admin = order_client_factory(user_id="admin-1", role="admin")

    response = admin.get("/restaurants/2/orders")

    assert response.status_code == 200
    assert len(response.json()) == 2


def test_restaurant_with_no_orders_returns_empty_list(
    order_client_factory,
):
    owner3 = order_client_factory(
        user_id="owner3",
        role="restaurant_owner",
    )

    response = owner3.get("/restaurants/3/orders")

    assert response.status_code == 200
    assert response.json() == []


def test_restaurant_orders_show_placed_for_older_orders(
    owner_client,
    populated_order_storage,
):
    write_orders(populated_order_storage, [make_status_order()])

    response = owner_client.get("/restaurants/1/orders")

    assert response.json()[0]["status"] == "placed"


def test_owner_cannot_see_another_restaurants_orders(owner_client):
    response = owner_client.get("/restaurants/2/orders")

    assert response.status_code == 403


def test_customer_cannot_see_restaurant_orders(customer_client):
    response = customer_client.get("/restaurants/1/orders")

    assert response.status_code == 403


def test_restaurant_orders_require_authentication(order_routes_client):
    response = order_routes_client.get("/restaurants/1/orders")

    assert response.status_code == 401


def test_restaurant_orders_return_404_for_missing_restaurant(
    owner_client,
):
    response = owner_client.get("/restaurants/999/orders")

    assert response.status_code == 404


# ============================================================
# Order Cancellation (Customer)
# ============================================================

def post_cancel(client, order_id):
    return client.post(f"/orders/{order_id}/cancel")


def test_customer_can_cancel_their_own_order(
    customer_client,
    populated_order_storage,
):
    response = post_cancel(customer_client, "order-1")

    assert response.status_code == 200
    assert response.json() == {"id": "order-1", "status": "cancelled"}
    assert read_orders(populated_order_storage)[0]["status"] == "cancelled"


def test_cancel_changes_nothing_else(
    customer_client,
    populated_order_storage,
    order_data,
):
    post_cancel(customer_client, "order-1")

    stored = read_orders(populated_order_storage)

    assert stored[0] == {**order_data[0], "status": "cancelled"}
    assert stored[1:] == order_data[1:]


def test_confirmed_order_can_be_cancelled(
    customer_client,
    populated_order_storage,
    order_data,
):
    orders = [{**order_data[0], "status": "confirmed"}, *order_data[1:]]
    write_orders(populated_order_storage, orders)

    response = post_cancel(customer_client, "order-1")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_cancel_response_has_only_id_and_status(customer_client):
    response = post_cancel(customer_client, "order-1")

    assert set(response.json()) == {"id", "status"}


@pytest.mark.parametrize(
    "status",
    ["preparing", "ready", "out_for_delivery", "delivered", "cancelled"],
)
def test_order_that_cannot_be_cancelled_returns_409(
    customer_client,
    populated_order_storage,
    order_data,
    status,
):
    orders = [{**order_data[0], "status": status}, *order_data[1:]]
    write_orders(populated_order_storage, orders)
    before = populated_order_storage.read_text(encoding="utf-8")

    response = post_cancel(customer_client, "order-1")

    assert response.status_code == 409
    assert populated_order_storage.read_text(encoding="utf-8") == before


def test_conflict_response_explains_the_problem(
    customer_client,
    populated_order_storage,
    order_data,
):
    orders = [{**order_data[0], "status": "preparing"}, *order_data[1:]]
    write_orders(populated_order_storage, orders)

    response = post_cancel(customer_client, "order-1")

    assert response.json()["detail"] == (
        "Order cannot be cancelled because it is preparing"
    )


def test_cancelling_twice_returns_409(customer_client):
    first = post_cancel(customer_client, "order-1")
    second = post_cancel(customer_client, "order-1")

    assert first.status_code == 200
    assert second.status_code == 409


def test_cancel_returns_404_for_missing_order(customer_client):
    response = post_cancel(customer_client, "missing-order")

    assert response.status_code == 404
    assert response.json()["detail"] == "Order not found"


def test_customer_cannot_cancel_another_customers_order(
    customer_client,
    populated_order_storage,
):
    before = populated_order_storage.read_text(encoding="utf-8")

    response = post_cancel(customer_client, "order-2")

    assert response.status_code == 403
    assert populated_order_storage.read_text(encoding="utf-8") == before


@pytest.mark.parametrize("role", ["restaurant_owner", "admin"])
def test_non_customer_cannot_cancel_an_order(
    order_client_factory,
    populated_order_storage,
    role,
):
    client = order_client_factory(user_id="someone", role=role)
    before = populated_order_storage.read_text(encoding="utf-8")

    response = post_cancel(client, "order-1")

    assert response.status_code == 403
    assert populated_order_storage.read_text(encoding="utf-8") == before


def test_cancel_requires_authentication(order_routes_client):
    response = post_cancel(order_routes_client, "order-1")

    assert response.status_code == 401


def test_cancel_rejects_invalid_token(order_routes_client):
    response = order_routes_client.post(
        "/orders/order-1/cancel",
        headers={"Authorization": "Bearer not-a-real-token"},
    )

    assert response.status_code == 401


# ============================================================
# Cancelled Orders in History (Customer)
# ============================================================

def test_cancelled_order_stays_in_order_history(customer_client):
    before = customer_client.get("/customers/customer-1/orders").json()

    cancel = customer_client.post("/orders/order-1/cancel")

    after = customer_client.get("/customers/customer-1/orders").json()

    assert cancel.status_code == 200
    assert len(after) == len(before)


def test_cancelled_order_in_history_keeps_its_details(
    customer_client,
    order_data,
):
    customer_client.post("/orders/order-1/cancel")

    history = customer_client.get("/customers/customer-1/orders").json()
    cancelled = next(o for o in history if o["id"] == "order-1")

    assert cancelled == {**order_data[0], "status": "cancelled"}


def test_cancelled_order_can_still_be_opened(customer_client):
    customer_client.post("/orders/order-1/cancel")

    order = customer_client.get("/orders/order-1")
    order_status = customer_client.get("/orders/order-1/status")

    assert order.status_code == 200
    assert order.json()["status"] == "cancelled"
    assert order_status.json() == {"id": "order-1", "status": "cancelled"}
