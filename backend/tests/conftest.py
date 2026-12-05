
"""
Shared fixtures for the backend automated test suite.

Pytest automatically discovers fixtures defined in conftest.py
and makes them available to tests within this directory
and its subdirectories.

These fixtures provide:
    - Sample restaurant and menu item records.
    - Temporary JSON storage.
    - FastAPI test clients.
    - Reduced password hashing costs.
    - Direct test account creation.
    - Customer registration utilities.
    - Access token and authentication header generation.
    - Configurable authentication dependency overrides.
    - Isolated service instances.

Shared fixtures reduce duplicated test setup and provide
consistent infrastructure across repository, service,
and API route tests.

Fixtures are function-scoped unless otherwise specified,
ensuring that individual tests receive independent state.

Feature-specific mocks and specialized test scenarios
should remain within their corresponding test modules.
"""


import json

import bcrypt
import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core import config
from app.core.security import (
    create_access_token,
    hash_password,
)
from app.main import app
from app.repositories.cart_repository import CartRepository
from app.services.cart_service import CartService

import app.services.order_service as order_service

from app.repositories.order_repository import (
    load_order_by_id,
    load_orders_by_customer,
    load_orders_by_restaurant,
    update_order_status,
)
from app.repositories.restaurant_repository import (
    load_restaurant_by_id,
)

from app.services import delivery_service

from app.repositories.order_repository import (
    load_orders,
    save_orders,
)

from app.repositories.restaurant_repository import (
    load_restaurant_by_id,
)


# ============================================================
# Sample Order Data
# ============================================================


@pytest.fixture
def order_data():
    """
    Provide sample orders belonging to different customers.

    Customer 1 has two orders associated with different
    restaurants.

    Customer 2 has one order.

    Customer 3 intentionally has no recorded orders.

    This arrangement supports individual order retrieval
    and customer-specific order history tests.
    """

    return [
        {
            "id": "order-1",
            "customer_id": "customer-1",
            "restaurant_id": 1,
            "items": [
                {
                    "item_id": "item-a",
                    "name": "Burger",
                    "description": "Test item",
                    "quantity": 2,
                    "unit_price": 10.0,
                    "total_price": 20.0,
                },
            ],
            "subtotal": 20.0,
            "total": 20.0,
            "status": "placed",
            "customer_snapshot": {
                "name": "Customer One",
                "address": "123 Main Street",
            },
            "restaurant_snapshot": {
                "name": "Restaurant One",
                "address": "100 Restaurant Street",
            },
        },
        {
            "id": "order-2",
            "customer_id": "customer-2",
            "restaurant_id": 2,
            "items": [
                {
                    "item_id": "item-c",
                    "name": "Pizza",
                    "description": "Test item",
                    "quantity": 1,
                    "unit_price": 12.0,
                    "total_price": 12.0,
                },
            ],
            "subtotal": 12.0,
            "total": 12.0,
            "status": "placed",
            "customer_snapshot": {
                "name": "Customer Two",
                "address": "456 Oak Avenue",
            },
            "restaurant_snapshot": {
                "name": "Restaurant Two",
                "address": "200 Restaurant Street",
            },
        },
        {
            "id": "order-3",
            "customer_id": "customer-1",
            "restaurant_id": 2,
            "items": [
                {
                    "item_id": "item-c",
                    "name": "Pizza",
                    "description": "Test item",
                    "quantity": 2,
                    "unit_price": 12.0,
                    "total_price": 24.0,
                },
            ],
            "subtotal": 24.0,
            "total": 24.0,
            "status": "placed",
            "customer_snapshot": {
                "name": "Customer One",
                "address": "123 Main Street",
            },
            "restaurant_snapshot": {
                "name": "Restaurant Two",
                "address": "200 Restaurant Street",
            },
        },
    ]


# ============================================================
# Isolated Order Storage
# ============================================================

@pytest.fixture
def isolated_order_storage(
    orders_file,
    monkeypatch,
):
    """
    Redirect order service operations to temporary storage.

    Args:
        orders_file: Shared temporary order JSON file.
        monkeypatch: Fixture for temporarily replacing
            repository references used by the order service.

    Returns:
        Path to the isolated order storage file.

    The repository functions are not replaced with hardcoded
    responses. Instead, their actual implementations are
    called using an explicit temporary storage path.

    This allows service behaviour and repository retrieval
    to be tested together without accessing development data.
    """

    def isolated_load_order(order_id):
        """
        Retrieve an individual order from temporary storage.
        """

        return load_order_by_id(
            order_id,
            path=orders_file,
        )

    def isolated_load_customer_orders(customer_id):
        """
        Retrieve customer-specific orders from test storage.
        """

        return load_orders_by_customer(
            customer_id,
            path=orders_file,
        )

    # Replace the repository references used by the service.
    monkeypatch.setattr(
        order_service,
        "load_order_by_id",
        isolated_load_order,
    )

    monkeypatch.setattr(
        order_service,
        "load_orders_by_customer",
        isolated_load_customer_orders,
    )

    def isolated_load_restaurant_orders(restaurant_id):
        """
        Retrieve restaurant-specific orders from test storage.
        """

        return load_orders_by_restaurant(
            restaurant_id,
            path=orders_file,
        )

    monkeypatch.setattr(
        order_service,
        "load_orders_by_restaurant",
        isolated_load_restaurant_orders,
    )

    def isolated_save_status(order_id, status):
        """
        Save an order's status in temporary storage.
        """

        return update_order_status(
            order_id,
            status,
            path=orders_file,
        )

    monkeypatch.setattr(
        order_service,
        "save_order_status",
        isolated_save_status,
    )

    return orders_file


@pytest.fixture
def isolated_restaurant_storage(
    restaurants_file,
    monkeypatch,
):
    """
    Redirect the order service's restaurant lookup to test data.

    Staff access to an order depends on who owns the order's
    restaurant. This fixture makes that lookup read the shared
    sample restaurants instead of the development data file.
    """

    def isolated_load_restaurant(restaurant_id):
        """
        Retrieve a restaurant from temporary storage.
        """

        return load_restaurant_by_id(
            restaurant_id,
            path=restaurants_file,
        )

    monkeypatch.setattr(
        order_service,
        "load_restaurant_by_id",
        isolated_load_restaurant,
    )

    return restaurants_file


@pytest.fixture
def populated_order_storage(
    isolated_order_storage,
    order_data,
):
    """
    Populate isolated order storage with sample records.

    The shared orders_file fixture begins with an empty
    JSON collection.

    This fixture adds the records required for retrieval
    and customer filtering tests.
    """

    isolated_order_storage.write_text(
        json.dumps(order_data),
        encoding="utf-8",
    )

    return isolated_order_storage


# ============================================================
# Sample Restaurant Data
# ============================================================

@pytest.fixture
def restaurant_data():
    """
    Provide three sample restaurants for isolated testing.

    The restaurants have different owners, cuisines, and
    ratings to support retrieval, filtering, and ownership
    verification tests.

    Restaurant 3 intentionally has no associated menu items,
    allowing empty menu behaviour to be tested.

    Returns:
        A list of dictionaries representing restaurant records.
    """

    return [
        {
            "id": 1,
            "owner_id": "owner1",
            "name": "Restaurant One",
            "cuisine": "Italian",
            "rating": 4.5,
            "address": "123 Main Street",
        },
        {
            "id": 2,
            "owner_id": "owner2",
            "name": "Restaurant Two",
            "cuisine": "Japanese",
            "rating": 4.0,
            "address": "456 Oak Avenue",
        },
        {
            "id": 3,
            "owner_id": "owner3",
            "name": "Restaurant With No Menu",
            "cuisine": "Canadian",
            "rating": 3.5,
            "address": "789 Pine Road",
        },
    ]


# ============================================================
# Sample Menu Item Data
# ============================================================

@pytest.fixture
def menu_data():
    """
    Provide sample menu items associated with test restaurants.

    Restaurant 1 has two menu items, Restaurant 2 has one,
    and Restaurant 3 has none.

    This arrangement supports restaurant-specific menu
    retrieval, restaurant association verification, and
    shopping cart operations.

    Returns:
        A list of dictionaries representing menu item records.
    """

    return [
        {
            "id": "item-a",
            "restaurant_id": 1,
            "name": "Burger",
            "description": "Test item",
            "price": 10.0,
            "available": True,
        },
        {
            "id": "item-b",
            "restaurant_id": 1,
            "name": "Fries",
            "description": "Test item",
            "price": 5.0,
            "available": True,
        },
        {
            "id": "item-c",
            "restaurant_id": 2,
            "name": "Pizza",
            "description": "Test item",
            "price": 12.0,
            "available": True,
        },
    ]


# ============================================================
# Temporary Restaurant Storage
# ============================================================

@pytest.fixture
def restaurants_file(tmp_path, restaurant_data):
    """
    Create temporary JSON storage containing sample restaurants.

    Args:
        tmp_path: Isolated temporary directory for the test.
        restaurant_data: Shared sample restaurant records.

    Returns:
        Path to the temporary restaurant JSON file.

    Repository and service functions must explicitly use
    this path or be redirected to it by a test fixture.
    """

    path = tmp_path / "restaurants.json"

    path.write_text(
        json.dumps(restaurant_data),
        encoding="utf-8",
    )

    return path


# ============================================================
# Temporary Menu Item Storage
# ============================================================

@pytest.fixture
def menu_items_file(tmp_path, menu_data):
    """
    Create temporary JSON storage containing sample menu items.

    Args:
        tmp_path: Isolated temporary directory for the test.
        menu_data: Shared sample menu item records.

    Returns:
        Path to the temporary menu item JSON file.

    This fixture may be requested independently when a test
    requires menu storage without restaurant storage.
    """

    path = tmp_path / "menu_items.json"

    path.write_text(
        json.dumps(menu_data),
        encoding="utf-8",
    )

    return path


@pytest.fixture
def data_files(restaurants_file, menu_items_file):
    """
    Provide temporary restaurant and menu item storage paths.

    Returns:
        A tuple containing:
            restaurants_file: Temporary restaurant storage path.
            menu_items_file: Temporary menu item storage path.

    This fixture retains the original combined storage
    interface used throughout the test suite.

    Tests requiring only one storage file may instead
    request the corresponding individual fixture.
    """

    return restaurants_file, menu_items_file


# ============================================================
# Temporary Customer Account Storage
# ============================================================

@pytest.fixture
def customers_file(tmp_path, monkeypatch):
    """
    Create and configure isolated customer account storage.

    Args:
        tmp_path: Isolated temporary directory for the test.
        monkeypatch: Fixture for temporarily replacing
            configuration attributes.

    Returns:
        Path to the temporary customer JSON file.

    The file is initialized with an empty account collection.

    Customer repository functions resolve the configured
    storage path at runtime, allowing config.CUSTOMERS_FILE
    to be temporarily redirected.

    Pytest restores the original configuration after the test.
    """

    path = tmp_path / "customers.json"

    path.write_text(
        "[]",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        config,
        "CUSTOMERS_FILE",
        path,
    )

    return path


# ============================================================
# Temporary Shopping Cart Storage
# ============================================================

@pytest.fixture
def carts_file(tmp_path):
    """
    Create temporary shopping cart storage.

    Args:
        tmp_path: Isolated temporary directory for the test.

    Returns:
        Path to the temporary cart JSON file.

    Cart storage is initialized as an empty JSON object
    because carts are indexed by customer identifier.

    This fixture creates the storage file but does not
    automatically redirect application dependencies.
    """

    path = tmp_path / "carts.json"

    path.write_text(
        "{}",
        encoding="utf-8",
    )

    return path


# ============================================================
# Temporary Order Storage
# ============================================================

@pytest.fixture
def orders_file(tmp_path):
    """
    Create temporary order storage.

    Args:
        tmp_path: Isolated temporary directory for the test.

    Returns:
        Path to the temporary order JSON file.

    Order storage is initialized as an empty JSON array.

    Tests may populate the file with their own sample records.

    This fixture creates isolated storage but does not
    automatically redirect the order repository.

    Repository functions using captured default path arguments
    must receive this path explicitly or be redirected through
    patched service dependencies.
    """

    path = tmp_path / "orders.json"

    path.write_text(
        "[]",
        encoding="utf-8",
    )

    return path



# ============================================================
# Sample Delivery Data
# ============================================================

@pytest.fixture
def delivery_data():
    """
    Provide sample delivery records in different states.

    Order 1 has a historical cancelled delivery and a
    currently assigned delivery.

    Order 2 has a completed delivery.

    Order 3 has a pending delivery without an assigned
    driver.

    Order 4 intentionally has no associated deliveries.

    This arrangement supports delivery retrieval, order
    filtering, driver filtering, and active delivery tests.
    """

    return [
        {
            "id": "delivery-1",
            "order_id": "order-1",
            "driver_id": None,
            "status": "cancelled",
            "created_at": "2026-01-01T10:00:00Z",
            "updated_at": "2026-01-01T10:05:00Z",
            "delivered_at": None,
        },
        {
            "id": "delivery-2",
            "order_id": "order-1",
            "driver_id": "driver-1",
            "status": "assigned",
            "created_at": "2026-01-01T10:10:00Z",
            "updated_at": "2026-01-01T10:15:00Z",
            "delivered_at": None,
        },
        {
            "id": "delivery-3",
            "order_id": "order-2",
            "driver_id": "driver-2",
            "status": "delivered",
            "created_at": "2026-01-01T11:00:00Z",
            "updated_at": "2026-01-01T11:30:00Z",
            "delivered_at": "2026-01-01T11:30:00Z",
        },
        {
            "id": "delivery-4",
            "order_id": "order-3",
            "driver_id": None,
            "status": "pending",
            "created_at": "2026-01-01T12:00:00Z",
            "updated_at": "2026-01-01T12:00:00Z",
            "delivered_at": None,
        },
    ]


# ============================================================
# Temporary Delivery Storage
# ============================================================

@pytest.fixture
def deliveries_file(tmp_path, monkeypatch):
    """
    Create and configure isolated delivery storage.

    Args:
        tmp_path: Isolated temporary directory for the test.
        monkeypatch: Fixture for temporarily replacing
            configuration attributes.

    Returns:
        Path to the temporary delivery JSON file.

    Delivery storage is initialized with an empty collection.

    Repository functions resolve the configured storage
    path at runtime, allowing config.DELIVERIES_FILE to
    be temporarily redirected.

    Pytest restores the original configuration after
    each test.
    """

    path = tmp_path / "deliveries.json"

    path.write_text(
        "[]",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        config,
        "DELIVERIES_FILE",
        path,
    )

    return path


@pytest.fixture
def populated_delivery_storage(
    deliveries_file,
    delivery_data,
):
    """
    Populate isolated delivery storage with sample records.

    The shared deliveries_file fixture begins with an
    empty JSON collection.

    This fixture adds records required for retrieval,
    filtering, persistence, and update tests.
    """

    deliveries_file.write_text(
        json.dumps(delivery_data),
        encoding="utf-8",
    )

    return deliveries_file



# ============================================================
# Isolated Delivery Service
# ============================================================

@pytest.fixture
def delivery_service_storage(
    populated_order_storage,
    restaurants_file,
    deliveries_file,
    monkeypatch,
):
    """
    Configure delivery service operations to use isolated
    JSON storage.

    Order and restaurant repository references are redirected
    to temporary storage paths.

    Delivery storage is redirected automatically through
    the shared deliveries_file fixture.

    This fixture supports both service-level tests and
    API route tests without duplicating storage configuration.
    """

    def isolated_load_order(order_id):
        return load_order_by_id(
            order_id,
            path=populated_order_storage,
        )

    def isolated_load_restaurant(restaurant_id):
        return load_restaurant_by_id(
            restaurant_id,
            path=restaurants_file,
        )

    monkeypatch.setattr(
        delivery_service,
        "load_order_by_id",
        isolated_load_order,
    )

    monkeypatch.setattr(
        delivery_service,
        "load_restaurant_by_id",
        isolated_load_restaurant,
    )


    # Redirect coordinated order and delivery updates
    # to isolated order storage.
    #
    # Delivery storage is resolved automatically through
    # the temporary delivery configuration.
    from app.repositories.delivery_repository import (
        update_delivery_and_order,
    )

    def isolated_coordinated_update(
        delivery,
        order,
        original_order,
    ):
        return update_delivery_and_order(
            delivery=delivery,
            order=order,
            original_order=original_order,
            order_path=populated_order_storage,
        )

    monkeypatch.setattr(
        delivery_service,
        "update_delivery_and_order",
        isolated_coordinated_update,
    )


    return populated_order_storage


@pytest.fixture
def set_order_status(delivery_service_storage):
    """
    Provide a utility for changing a stored order's status.

    Tests may prepare orders in different lifecycle stages
    without depending on order management endpoints.
    """

    def _set(order_id, status):
        orders = load_orders(
            path=delivery_service_storage,
        )

        for order in orders:
            if order["id"] == order_id:
                order["status"] = status

                save_orders(
                    orders,
                    path=delivery_service_storage,
                )

                return order

        raise AssertionError("Test order not found")

    return _set


# ============================================================
# Test Driver Accounts
# ============================================================

@pytest.fixture
def driver_accounts(add_account):
    """
    Provide driver accounts with different eligibility states.

    The collection contains:
        - Two active drivers.
        - One inactive driver.
        - One active customer without the driver role.

    These accounts support initial assignment, reassignment,
    account eligibility, and authorization tests.

    Accounts are persisted using the shared add_account
    fixture and isolated customer account storage.
    """

    return {
        "active": add_account(
            account_id="driver-1",
            role="driver",
            active=True,
            name="Driver One",
        ),
        "alternative": add_account(
            account_id="driver-2",
            role="driver",
            active=True,
            name="Driver Two",
        ),
        "inactive": add_account(
            account_id="driver-3",
            role="driver",
            active=False,
            name="Inactive Driver",
        ),
        "customer": add_account(
            account_id="non-driver-1",
            role="customer",
            active=True,
            name="Customer One",
        ),
    }


# ============================================================
# Delivery Lifecycle Fixtures
# ============================================================

@pytest.fixture
def pending_delivery(
    set_order_status,
):
    """
    Create a pending delivery for an eligible order.

    The associated order belongs to Restaurant 1 and
    is placed in the ready status before creation.

    Delivery creation uses the actual service rather
    than manually constructing a stored delivery record.

    This fixture supports tests for subsequent delivery
    operations, including driver assignment and status
    progression.
    """

    set_order_status("order-1", "ready")

    user = {
        "id": "admin-1",
        "role": "admin",
        "active": True,
    }

    return delivery_service.create_delivery(
        order_id="order-1",
        user=user,
    )


@pytest.fixture
def assigned_delivery(
    pending_delivery,
    driver_accounts,
):
    """
    Create an assigned delivery for an eligible order.

    The delivery is initially created in the pending
    status and subsequently assigned to an active driver
    using the actual delivery service.

    This fixture supports delivery retrieval, ownership
    validation, and subsequent status progression tests.
    """

    user = {
        "id": "admin-1",
        "role": "admin",
        "active": True,
    }

    return delivery_service.assign_driver(
        delivery_id=pending_delivery["id"],
        driver_id=driver_accounts["active"]["id"],
        user=user,
    )



@pytest.fixture
def dispatched_delivery(
    assigned_delivery,
):
    """
    Provide a dispatched delivery and its associated
    order in isolated persistent storage.

    The delivery is created, assigned, and dispatched
    through the actual delivery service.

    Both the delivery and associated order should
    have the out_for_delivery status.
    """

    return delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user={
            "id": "admin-1",
            "role": "admin",
            "active": True,
        },
    )


@pytest.fixture
def completed_delivery(
    dispatched_delivery,
):
    """
    Provide a completed delivery and its associated
    delivered order in isolated persistent storage.

    Completion occurs through the actual delivery
    service so that status synchronization and
    completion timestamps are applied.
    """

    return delivery_service.update_delivery_status(
        delivery_id=dispatched_delivery["id"],
        new_status="delivered",
        user={
            "id": "admin-1",
            "role": "admin",
            "active": True,
        },
    )


@pytest.fixture
def cancelled_delivery(
    pending_delivery,
):
    """
    Provide a delivery cancelled before dispatch.

    The associated order remains available for
    subsequent delivery creation.
    """

    return delivery_service.update_delivery_status(
        delivery_id=pending_delivery["id"],
        new_status="cancelled",
        user={
            "id": "admin-1",
            "role": "admin",
            "active": True,
        },
    )


@pytest.fixture
def retrieval_storage(
    delivery_service_storage,
    populated_delivery_storage,
):
    """
    Configure isolated storage containing existing
    orders, restaurants, and delivery records.

    The stored delivery collection includes:
        - A cancelled delivery associated with Order 1.
        - An assigned delivery associated with Order 1.
        - A completed delivery associated with Order 2.
        - A pending delivery associated with Order 3.

    This fixture supports retrieval tests involving
    multiple customers, restaurants, and delivery statuses.

    Existing delivery records are loaded directly from
    test data because retrieval does not require orders
    to remain eligible for delivery creation.
    """

    return populated_delivery_storage


# ============================================================
# FastAPI Test Clients
# ============================================================

@pytest.fixture
def api_client():
    """
    Provide a test client for the production FastAPI application.

    TestClient sends simulated HTTP requests directly to
    the application without requiring a running server.

    Existing dependency overrides are temporarily removed
    so each client begins with the application's normal
    dependency configuration.

    The previous dependency state is restored after testing,
    including when a test fails.

    This fixture does not automatically isolate storage.
    Tests must request or configure the necessary storage
    fixtures before invoking data-dependent endpoints.
    """

    previous_overrides = app.dependency_overrides.copy()

    app.dependency_overrides.clear()

    try:
        with TestClient(app) as client:
            yield client

    finally:
        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            previous_overrides
        )


@pytest.fixture
def authenticated_api_client(api_client, customers_file):
    """
    Provide a test client configured for real authentication.

    Customer account storage is redirected to a temporary
    JSON file.

    Authentication dependencies remain active, allowing
    tests to use actual signed bearer tokens and stored
    account information.

    This fixture does not automatically authenticate a user.
    Tests must supply authentication headers where required.
    """

    return api_client


# ============================================================
# Password Hashing Configuration
# ============================================================

@pytest.fixture(autouse=True)
def fast_password_hashing(monkeypatch):
    """
    Reduce bcrypt's default computational cost during tests.

    bcrypt is deliberately computationally expensive to
    make password guessing more difficult.

    Reducing the default cost factor improves test execution
    speed while preserving the actual password hashing and
    verification implementations.

    This fixture is applied automatically to tests within
    its scope.

    The original bcrypt function is restored after testing.
    """

    real_gensalt = bcrypt.gensalt

    # Use bcrypt's minimum supported cost factor when
    # the hashing implementation does not specify one.
    monkeypatch.setattr(
        bcrypt,
        "gensalt",
        lambda rounds=4, **kwargs: real_gensalt(
            rounds=rounds,
            **kwargs,
        ),
    )


# ============================================================
# Direct Test Account Creation
# ============================================================

@pytest.fixture
def add_account(customers_file):
    """
    Provide a utility for inserting accounts into test storage.

    Args:
        customers_file: Temporary customer account storage.

    Returns:
        A callable that creates and persists an account.

    Direct account creation bypasses public registration.

    This allows tests to create restaurant owners,
    administrators, and inactive accounts that cannot be
    created through ordinary customer registration.
    """

    def _add(
        account_id="customer-1",
        email=None,
        password="Password123",
        role="customer",
        active=True,
        name="Test User",
    ):
        """
        Create and persist a test account.

        Args:
            account_id: Identifier assigned to the account.
            email: Optional account email address.
            password: Plain-text test password.
            role: Account role.
            active: Account activation status.
            name: Account display name.

        Returns:
            The complete stored account dictionary.

        The actual password hashing utility is used to
        generate the account's password hash.
        """

        record = {
            "id": account_id,
            "name": name,
            "email": email or f"{account_id}@example.com",
            "address": None,
            "role": role,
            "active": active,
            "password_hash": hash_password(password),
        }

        # Preserve existing accounts when inserting
        # another test record.
        accounts = json.loads(
            customers_file.read_text(
                encoding="utf-8"
            )
        )

        accounts.append(record)

        customers_file.write_text(
            json.dumps(accounts),
            encoding="utf-8",
        )

        return record

    return _add


# ============================================================
# Customer Registration Utility
# ============================================================

@pytest.fixture
def register_customer(customers_file):
    """
    Provide a utility for registering customers through the API.

    Customer storage is isolated before registration requests
    are submitted.

    Returns:
        A callable accepting a test client, email address,
        and optional request property overrides.

    Unlike add_account, this fixture exercises the actual
    registration route, request validation, customer service,
    and customer repository.

    The raw HTTP response is returned so tests can verify
    successful and unsuccessful registration requests.
    """

    def _register(
        client,
        email="ana@example.com",
        **overrides,
    ):
        """
        Submit a customer registration request.

        Args:
            client: FastAPI test client.
            email: Email address assigned to the customer.
            **overrides: Alternative or additional properties
                supplied in the request body.

        Returns:
            The HTTP response from the registration endpoint.
        """

        body = {
            "name": "Ana",
            "email": email,
            "password": "Password123",
        }

        body.update(overrides)

        return client.post(
            "/customers/register",
            json=body,
        )

    return _register


# ============================================================
# Authentication Header Generation
# ============================================================

@pytest.fixture
def auth_headers():
    """
    Provide a utility for generating bearer authentication headers.

    Returns:
        A callable that creates a signed access token
        and returns its associated Authorization header.

    This allows protected endpoints to be tested without
    submitting a separate login request for every operation.

    Account records required for successful authentication
    must be established separately.
    """

    def _headers(user_id, role="customer"):
        """
        Generate a bearer authentication header.

        Args:
            user_id: Identifier included in the access token.
            role: Account role included in the access token.

        Returns:
            A dictionary containing the Authorization header.
        """

        token = create_access_token(
            user_id,
            role,
        )

        return {
            "Authorization": f"Bearer {token}"
        }

    return _headers


# ============================================================
# Authentication Dependency Overrides
# ============================================================

@pytest.fixture
def override_user(api_client, monkeypatch):
    """
    Provide a utility for simulating authenticated users.

    Args:
        api_client: Test client whose dependency state
            has been initialized for the current test.
        monkeypatch: Fixture for temporarily modifying
            application dependency overrides.

    Returns:
        A callable that configures a simulated user and
        returns their mutable authentication context.

    Authentication overrides bypass token validation
    and stored account retrieval.

    They are appropriate for testing feature-specific
    authorization and business logic, but must not replace
    genuine authentication in token validation tests.

    Pytest and the client fixture restore dependency state
    automatically after each test.
    """

    def _override(
        user_id="customer-1",
        role="customer",
        active=True,
    ):
        """
        Configure a simulated authenticated user.

        Args:
            user_id: Identifier of the simulated account.
            role: Role assigned to the simulated account.
            active: Account activation status.

        Returns:
            A mutable dictionary representing the simulated
            authentication context.
        """

        user = {
            "id": user_id,
            "role": role,
            "active": active,
        }

        monkeypatch.setitem(
            app.dependency_overrides,
            get_current_user,
            lambda: user,
        )

        return user

    return _override


# ============================================================
# Isolated Shopping Cart Service
# ============================================================

@pytest.fixture
def isolated_cart_service(carts_file, data_files):
    """
    Provide a cart service using temporary JSON storage.

    Args:
        carts_file: Temporary shopping cart storage.
        data_files: Temporary restaurant and menu storage.

    Returns:
        A CartService instance configured with an isolated
        CartRepository and catalog storage paths.

    Tests use the actual service and repository logic
    without accessing development data.

    This fixture may be used directly by service tests
    or injected into API routes through dependency overrides.
    """

    return CartService(
        CartRepository(carts_file),
        *data_files,
    )


# ============================================================
# Delivery Status Transition Validation
# ============================================================

@pytest.mark.parametrize(
    "current_status,new_status",
    [
        ("pending", "cancelled"),
        ("assigned", "cancelled"),
        ("assigned", "out_for_delivery"),
        ("out_for_delivery", "delivered"),
    ],
)
def test_validate_supported_delivery_status_transition(
    current_status,
    new_status,
):
    """
    Verify that supported delivery status transitions
    pass lifecycle validation.
    """

    delivery = {
        "status": current_status,
    }

    delivery_service.validate_delivery_status_transition(
        delivery,
        new_status,
    )


@pytest.mark.parametrize(
    "current_status,new_status",
    [
        # Driver assignment must use its own operation.
        ("pending", "assigned"),

        # Pending deliveries cannot skip assignment.
        ("pending", "pending"),
        ("pending", "out_for_delivery"),
        ("pending", "delivered"),

        # Assigned deliveries cannot move backwards
        # or skip dispatch.
        ("assigned", "pending"),
        ("assigned", "assigned"),
        ("assigned", "delivered"),

        # Dispatched deliveries cannot be reassigned,
        # cancelled, or dispatched again.
        ("out_for_delivery", "pending"),
        ("out_for_delivery", "assigned"),
        ("out_for_delivery", "out_for_delivery"),
        ("out_for_delivery", "cancelled"),

        # Delivered records are terminal.
        ("delivered", "pending"),
        ("delivered", "assigned"),
        ("delivered", "out_for_delivery"),
        ("delivered", "delivered"),
        ("delivered", "cancelled"),

        # Cancelled records are terminal.
        ("cancelled", "pending"),
        ("cancelled", "assigned"),
        ("cancelled", "out_for_delivery"),
        ("cancelled", "delivered"),
        ("cancelled", "cancelled"),

        # Unsupported status values.
        ("assigned", "unknown"),
        ("assigned", ""),
        ("assigned", "OUT_FOR_DELIVERY"),
    ],
)
def test_reject_unsupported_delivery_status_transition(
    current_status,
    new_status,
):
    """
    Verify that invalid lifecycle transitions raise
    an invalid operation exception.
    """

    delivery = {
        "status": current_status,
    }

    with pytest.raises(InvalidOperationError):

        delivery_service.validate_delivery_status_transition(
            delivery,
            new_status,
        )


# ============================================================
# Successful Delivery Dispatch
# ============================================================

def test_dispatch_delivery(
    assigned_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that an assigned delivery can be dispatched
    when its associated order is ready.
    """

    result = delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    assert result["status"] == "out_for_delivery"

    assert result["driver_id"] == (
        assigned_delivery["driver_id"]
    )

    assert result["delivered_at"] is None

    assert load_delivery_by_id(
        assigned_delivery["id"]
    ) == result


def test_dispatch_synchronizes_order_status(
    dispatched_delivery,
    delivery_service_storage,
):
    """
    Verify that dispatching a delivery also marks
    its associated order as out for delivery.
    """

    order = load_order_by_id(
        dispatched_delivery["order_id"],
        path=delivery_service_storage,
    )

    assert dispatched_delivery["status"] == (
        "out_for_delivery"
    )

    assert order["status"] == "out_for_delivery"


def test_dispatch_preserves_delivery_information(
    assigned_delivery,
    admin_user,
):
    """
    Verify that dispatch does not alter delivery
    identifiers, associations, or creation timestamps.
    """

    result = delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    for field in (
        "id",
        "order_id",
        "driver_id",
        "created_at",
    ):
        assert result[field] == assigned_delivery[field]


def test_dispatch_updates_modification_timestamp(
    assigned_delivery,
    admin_user,
):
    """
    Verify that dispatch records an updated UTC
    modification timestamp.
    """

    before = datetime.now(timezone.utc)

    result = delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    after = datetime.now(timezone.utc)

    updated_at = datetime.fromisoformat(
        result["updated_at"].replace("Z", "+00:00")
    )

    assert updated_at.utcoffset() == timedelta(0)
    assert before <= updated_at <= after


def test_dispatch_preserves_unrelated_orders(
    assigned_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that dispatch modifies only the associated
    order and its lifecycle status.
    """

    before = load_orders(
        path=delivery_service_storage,
    )

    delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    expected = [
        {
            **order,
            "status": "out_for_delivery",
        }
        if order["id"] == assigned_delivery["order_id"]
        else order
        for order in before
    ]

    assert load_orders(
        path=delivery_service_storage,
    ) == expected


# ============================================================
# Delivery Dispatch Requirements
# ============================================================

@pytest.mark.parametrize(
    "order_status",
    [
        "placed",
        "confirmed",
        "preparing",
        "out_for_delivery",
        "delivered",
        "cancelled",
        "unknown",
    ],
)
def test_dispatch_requires_ready_order(
    assigned_delivery,
    set_order_status,
    delivery_service_storage,
    admin_user,
    order_status,
):
    """
    Verify that only ready orders may be dispatched.

    Unsuccessful dispatch must preserve both
    delivery and order storage.
    """

    set_order_status(
        assigned_delivery["order_id"],
        order_status,
    )

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(
        InvalidOperationError,
        match="Order must be ready",
    ):

        delivery_service.update_delivery_status(
            delivery_id=assigned_delivery["id"],
            new_status="out_for_delivery",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_pending_delivery_cannot_be_dispatched(
    pending_delivery,
    admin_user,
):
    """
    Verify that pending deliveries cannot bypass
    the driver assignment stage.
    """

    before = load_deliveries()

    with pytest.raises(InvalidOperationError):

        delivery_service.update_delivery_status(
            delivery_id=pending_delivery["id"],
            new_status="out_for_delivery",
            user=admin_user,
        )

    assert load_deliveries() == before


def test_dispatch_requires_assigned_driver(
    assigned_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that even an assigned delivery record
    cannot be dispatched without a driver identifier.

    This test represents inconsistent stored data.
    """

    deliveries = load_deliveries()

    for delivery in deliveries:

        if delivery["id"] == assigned_delivery["id"]:
            delivery["driver_id"] = None

    save_deliveries(deliveries)

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(
        InvalidOperationError,
        match="Delivery must have an assigned driver",
    ):

        delivery_service.update_delivery_status(
            delivery_id=assigned_delivery["id"],
            new_status="out_for_delivery",
            user=admin_user,
        )

    assert load_deliveries() == deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


@pytest.mark.parametrize(
    "account",
    [
        None,
        {
            "role": "driver",
            "active": False,
        },
        {
            "role": "customer",
            "active": True,
        },
    ],
    ids=[
        "missing-driver",
        "inactive-driver",
        "changed-role",
    ],
)
def test_dispatch_revalidates_driver_eligibility(
    assigned_delivery,
    delivery_service_storage,
    admin_user,
    monkeypatch,
    account,
):
    """
    Verify that dispatch revalidates driver eligibility
    rather than relying on the original assignment.

    Accounts may have been deleted, deactivated,
    or assigned a different role after assignment.
    """

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    monkeypatch.setattr(
        delivery_service,
        "load_customer_by_id",
        lambda driver_id: account,
    )

    expected_error = (
        ResourceNotFoundError
        if account is None
        else InvalidOperationError
    )

    with pytest.raises(expected_error):

        delivery_service.update_delivery_status(
            delivery_id=assigned_delivery["id"],
            new_status="out_for_delivery",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


# ============================================================
# Driver Dispatch Availability
# ============================================================

@pytest.fixture
def second_assigned_delivery(
    assigned_delivery,
    set_order_status,
    admin_user,
):
    """
    Provide a second delivery assigned to the same
    driver as the first assigned delivery.
    """

    set_order_status(
        "order-2",
        "ready",
    )

    second = delivery_service.create_delivery(
        order_id="order-2",
        user=admin_user,
    )

    return delivery_service.assign_driver(
        delivery_id=second["id"],
        driver_id=assigned_delivery["driver_id"],
        user=admin_user,
    )


def test_driver_cannot_dispatch_two_deliveries(
    assigned_delivery,
    second_assigned_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that a driver cannot simultaneously have
    two deliveries out for delivery.
    """

    delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(
        ResourceConflictError,
        match="Driver already has a delivery",
    ):

        delivery_service.update_delivery_status(
            delivery_id=second_assigned_delivery["id"],
            new_status="out_for_delivery",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_driver_available_after_delivery_completion(
    assigned_delivery,
    second_assigned_delivery,
    admin_user,
):
    """
    Verify that completing a dispatched delivery
    makes its driver available for another delivery.
    """

    delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="delivered",
        user=admin_user,
    )

    result = delivery_service.update_delivery_status(
        delivery_id=second_assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    assert result["status"] == "out_for_delivery"


def test_different_drivers_can_dispatch_simultaneously(
    assigned_delivery,
    second_assigned_delivery,
    driver_accounts,
    admin_user,
):
    """
    Verify that the dispatch restriction applies to
    individual drivers rather than all deliveries.
    """

    delivery_service.assign_driver(
        delivery_id=second_assigned_delivery["id"],
        driver_id=driver_accounts["alternative"]["id"],
        user=admin_user,
    )

    first = delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    second = delivery_service.update_delivery_status(
        delivery_id=second_assigned_delivery["id"],
        new_status="out_for_delivery",
        user=admin_user,
    )

    assert first["status"] == "out_for_delivery"
    assert second["status"] == "out_for_delivery"

    assert first["driver_id"] != second["driver_id"]


def test_concurrent_dispatch_prevents_driver_conflict(
    assigned_delivery,
    second_assigned_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that simultaneous dispatch requests for
    the same driver cannot bypass availability checks.

    Exactly one dispatch should succeed.
    """

    barrier = Barrier(2)

    def attempt_dispatch(delivery_id):

        barrier.wait(timeout=5)

        try:

            delivery_service.update_delivery_status(
                delivery_id=delivery_id,
                new_status="out_for_delivery",
                user=admin_user,
            )

            return "success"

        except ResourceConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as executor:

        first = executor.submit(
            attempt_dispatch,
            assigned_delivery["id"],
        )

        second = executor.submit(
            attempt_dispatch,
            second_assigned_delivery["id"],
        )

        outcomes = [
            first.result(timeout=10),
            second.result(timeout=10),
        ]

    assert sorted(outcomes) == [
        "conflict",
        "success",
    ]

    deliveries = [
        load_delivery_by_id(
            assigned_delivery["id"]
        ),
        load_delivery_by_id(
            second_assigned_delivery["id"]
        ),
    ]

    assert {
        delivery["status"]
        for delivery in deliveries
    } == {
        "assigned",
        "out_for_delivery",
    }

    # Verify that the successful dispatch synchronized
    # its order while the rejected dispatch did not.
    for delivery in deliveries:

        order = load_order_by_id(
            delivery["order_id"],
            path=delivery_service_storage,
        )

        expected_status = (
            "out_for_delivery"
            if delivery["status"] == "out_for_delivery"
            else "ready"
        )

        assert order["status"] == expected_status


# ============================================================
# Delivery Completion
# ============================================================

def test_complete_delivery(
    dispatched_delivery,
    admin_user,
):
    """
    Verify that a dispatched delivery can be
    successfully completed.
    """

    result = delivery_service.update_delivery_status(
        delivery_id=dispatched_delivery["id"],
        new_status="delivered",
        user=admin_user,
    )

    assert result["status"] == "delivered"

    assert load_delivery_by_id(
        result["id"]
    ) == result


def test_completion_synchronizes_order_status(
    completed_delivery,
    delivery_service_storage,
):
    """
    Verify that delivery completion marks the
    associated order as delivered.
    """

    order = load_order_by_id(
        completed_delivery["order_id"],
        path=delivery_service_storage,
    )

    assert completed_delivery["status"] == "delivered"
    assert order["status"] == "delivered"


def test_completion_records_utc_timestamp(
    dispatched_delivery,
    admin_user,
):
    """
    Verify that completion records a UTC timestamp
    corresponding to the completion operation.
    """

    before = datetime.now(timezone.utc)

    result = delivery_service.update_delivery_status(
        delivery_id=dispatched_delivery["id"],
        new_status="delivered",
        user=admin_user,
    )

    after = datetime.now(timezone.utc)

    delivered_at = datetime.fromisoformat(
        result["delivered_at"].replace("Z", "+00:00")
    )

    assert delivered_at.utcoffset() == timedelta(0)
    assert before <= delivered_at <= after

    # Completion and modification must use the
    # same timestamp.
    assert result["delivered_at"] == result["updated_at"]


def test_completion_preserves_delivery_information(
    dispatched_delivery,
    admin_user,
):
    """
    Verify that completion preserves the original
    delivery identifiers and associations.
    """

    result = delivery_service.update_delivery_status(
        delivery_id=dispatched_delivery["id"],
        new_status="delivered",
        user=admin_user,
    )

    for field in (
        "id",
        "order_id",
        "driver_id",
        "created_at",
    ):
        assert result[field] == dispatched_delivery[field]


@pytest.mark.parametrize(
    "order_status",
    [
        "placed",
        "confirmed",
        "preparing",
        "ready",
        "delivered",
        "cancelled",
        "unknown",
    ],
)
def test_completion_requires_dispatched_order(
    dispatched_delivery,
    set_order_status,
    delivery_service_storage,
    admin_user,
    order_status,
):
    """
    Verify that completing a delivery requires its
    associated order to be out for delivery.
    """

    set_order_status(
        dispatched_delivery["order_id"],
        order_status,
    )

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(
        InvalidOperationError,
        match="Order must be out for delivery",
    ):

        delivery_service.update_delivery_status(
            delivery_id=dispatched_delivery["id"],
            new_status="delivered",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_completion_requires_driver_association(
    dispatched_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that an inconsistent dispatched delivery
    without a driver cannot be completed.
    """

    deliveries = load_deliveries()

    for delivery in deliveries:

        if delivery["id"] == dispatched_delivery["id"]:
            delivery["driver_id"] = None

    save_deliveries(deliveries)

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(
        InvalidOperationError,
        match="Delivery must have an assigned driver",
    ):

        delivery_service.update_delivery_status(
            delivery_id=dispatched_delivery["id"],
            new_status="delivered",
            user=admin_user,
        )

    assert load_deliveries() == deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_completion_allowed_after_driver_deactivation(
    dispatched_delivery,
    admin_user,
    monkeypatch,
):
    """
    Verify that driver deactivation after dispatch
    does not prevent authorized delivery completion.
    """

    monkeypatch.setattr(
        delivery_service,
        "load_customer_by_id",
        lambda driver_id: {
            "id": driver_id,
            "role": "driver",
            "active": False,
        },
    )

    result = delivery_service.update_delivery_status(
        delivery_id=dispatched_delivery["id"],
        new_status="delivered",
        user=admin_user,
    )

    assert result["status"] == "delivered"


def test_completed_delivery_cannot_be_completed_again(
    completed_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that repeated completion is rejected
    without overwriting the original completion timestamp.
    """

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(InvalidOperationError):

        delivery_service.update_delivery_status(
            delivery_id=completed_delivery["id"],
            new_status="delivered",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


# ============================================================
# Delivery Cancellation
# ============================================================

@pytest.mark.parametrize(
    "fixture_name",
    [
        "pending_delivery",
        "assigned_delivery",
    ],
)
def test_cancel_delivery_before_dispatch(
    request,
    fixture_name,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that pending and assigned deliveries
    may be cancelled without changing their orders.
    """

    delivery = request.getfixturevalue(
        fixture_name
    )

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    result = delivery_service.update_delivery_status(
        delivery_id=delivery["id"],
        new_status="cancelled",
        user=admin_user,
    )

    assert result["status"] == "cancelled"
    assert result["delivered_at"] is None
    assert result["driver_id"] == delivery["driver_id"]

    assert load_delivery_by_id(
        delivery["id"]
    ) == result

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_cancelled_delivery_allows_replacement(
    cancelled_delivery,
    admin_user,
):
    """
    Verify that cancelling a delivery releases its
    order for subsequent delivery creation.

    The cancelled record remains stored as part
    of the order's delivery history.
    """

    replacement = delivery_service.create_delivery(
        order_id=cancelled_delivery["order_id"],
        user=admin_user,
    )

    assert replacement["id"] != cancelled_delivery["id"]
    assert replacement["status"] == "pending"

    assert replacement["order_id"] == (
        cancelled_delivery["order_id"]
    )

    assert load_delivery_by_id(
        cancelled_delivery["id"]
    )["status"] == "cancelled"


@pytest.mark.parametrize(
    "fixture_name",
    [
        "dispatched_delivery",
        "completed_delivery",
        "cancelled_delivery",
    ],
)
def test_cancellation_rejects_ineligible_delivery(
    request,
    fixture_name,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that dispatched and terminal deliveries
    cannot be cancelled through status progression.
    """

    delivery = request.getfixturevalue(
        fixture_name
    )

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(InvalidOperationError):

        delivery_service.update_delivery_status(
            delivery_id=delivery["id"],
            new_status="cancelled",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


# ============================================================
# Delivery Status Update Authorization
# ============================================================

@pytest.mark.parametrize(
    "role",
    [
        "customer",
        "driver",
        "unknown",
    ],
)
def test_unauthorized_role_cannot_update_delivery_status(
    assigned_delivery,
    delivery_service_storage,
    role,
):
    """
    Verify that unauthorized account roles cannot
    modify delivery or associated order statuses.
    """

    user = {
        "id": "unauthorized-1",
        "role": role,
        "active": True,
    }

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(PermissionDeniedError):

        delivery_service.update_delivery_status(
            delivery_id=assigned_delivery["id"],
            new_status="out_for_delivery",
            user=user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


@pytest.mark.parametrize(
    "role",
    [
        "admin",
        "restaurant_owner",
    ],
)
def test_inactive_staff_cannot_update_delivery_status(
    assigned_delivery,
    role,
):
    """
    Verify that inactive staff cannot modify
    delivery statuses.
    """

    user = {
        "id": "inactive-staff",
        "role": role,
        "active": False,
    }

    with pytest.raises(
        PermissionDeniedError,
        match="Account is inactive",
    ):

        delivery_service.update_delivery_status(
            delivery_id=assigned_delivery["id"],
            new_status="out_for_delivery",
            user=user,
        )


def test_owner_can_dispatch_own_restaurant_delivery(
    assigned_delivery,
    owner_user,
):
    """
    Verify that restaurant owners can dispatch
    deliveries belonging to restaurants they own.
    """

    result = delivery_service.update_delivery_status(
        delivery_id=assigned_delivery["id"],
        new_status="out_for_delivery",
        user=owner_user,
    )

    assert result["status"] == "out_for_delivery"


def test_owner_cannot_update_other_restaurant_delivery(
    second_assigned_delivery,
    delivery_service_storage,
    owner_user,
):
    """
    Verify that restaurant owners cannot update
    deliveries belonging to unrelated restaurants.
    """

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    with pytest.raises(PermissionDeniedError):

        delivery_service.update_delivery_status(
            delivery_id=second_assigned_delivery["id"],
            new_status="out_for_delivery",
            user=owner_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders


def test_status_update_authorizes_before_lookup(
    monkeypatch,
):
    """
    Verify that unauthorized roles are rejected
    before delivery records are retrieved.
    """

    def unexpected_lookup(delivery_id):

        pytest.fail(
            "Delivery retrieved before authorization"
        )

    monkeypatch.setattr(
        delivery_service,
        "get_delivery",
        unexpected_lookup,
    )

    user = {
        "id": "customer-1",
        "role": "customer",
        "active": True,
    }

    with pytest.raises(PermissionDeniedError):

        delivery_service.update_delivery_status(
            delivery_id="delivery-1",
            new_status="cancelled",
            user=user,
        )


# ============================================================
# Status Update Resource Validation
# ============================================================

def test_update_delivery_status_delivery_not_found(
    delivery_service_storage,
    admin_user,
):
    """
    Verify that updating a nonexistent delivery
    raises a resource not found exception.
    """

    with pytest.raises(
        ResourceNotFoundError,
        match="Delivery not found",
    ):

        delivery_service.update_delivery_status(
            delivery_id="missing-delivery",
            new_status="cancelled",
            user=admin_user,
        )


def test_status_update_requires_existing_order(
    assigned_delivery,
    delivery_service_storage,
    admin_user,
):
    """
    Verify that an orphaned delivery cannot
    progress without its associated order.
    """

    orders = load_orders(
        path=delivery_service_storage,
    )

    remaining = [
        order
        for order in orders
        if order["id"] != assigned_delivery["order_id"]
    ]

    save_orders(
        remaining,
        path=delivery_service_storage,
    )

    before_deliveries = load_deliveries()

    with pytest.raises(
        ResourceNotFoundError,
        match="Order not found",
    ):

        delivery_service.update_delivery_status(
            delivery_id=assigned_delivery["id"],
            new_status="out_for_delivery",
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries


# ============================================================
# Delivery Status Persistence Recovery
# ============================================================

@pytest.mark.parametrize(
    "fixture_name,new_status",
    [
        ("assigned_delivery", "out_for_delivery"),
        ("dispatched_delivery", "delivered"),
    ],
)
def test_status_update_recovers_from_persistence_failure(
    request,
    fixture_name,
    new_status,
    delivery_service_storage,
    admin_user,
    monkeypatch,
):
    """
    Verify that unsuccessful delivery persistence
    restores the associated order during dispatch
    and completion operations.
    """

    delivery = request.getfixturevalue(
        fixture_name
    )

    before_deliveries = load_deliveries()

    before_orders = load_orders(
        path=delivery_service_storage,
    )

    def failed_delivery_update(
        delivery,
        path=None,
    ):

        raise OSError(
            "Simulated delivery persistence failure"
        )

    monkeypatch.setattr(
        delivery_repository,
        "update_delivery",
        failed_delivery_update,
    )

    with pytest.raises(
        OSError,
        match="Simulated delivery persistence failure",
    ):

        delivery_service.update_delivery_status(
            delivery_id=delivery["id"],
            new_status=new_status,
            user=admin_user,
        )

    assert load_deliveries() == before_deliveries

    assert load_orders(
        path=delivery_service_storage,
    ) == before_orders
