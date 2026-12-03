
"""
Basic application health and routing tests.

These tests verify:
    - Successful responses from the health-check endpoint.
    - Correct handling of requests to undefined endpoints.

These tests provide basic verification that the FastAPI
application can process HTTP requests and resolve routes.

The health endpoint indicates application responsiveness.
It does not independently verify persistent storage,
authentication services, or other application dependencies.

No temporary storage or mocked business logic is required.
"""


import pytest


# ============================================================
# Test Fixtures
# ============================================================


@pytest.fixture
def client(api_client):
    """
    Provide a test client for basic application tests.
    """

    return api_client



# ============================================================
# Application Health Check
# ============================================================

def test_health(client):
    """
    Verify that the application health endpoint is responsive.

    The endpoint should return HTTP 200 and the expected
    application status message.

    This confirms basic application availability rather
    than the health of every application dependency.
    """

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "OK"
    }


# ============================================================
# Unknown Endpoint Handling
# ============================================================

def test_invalid_endpoint(client):
    """
    Verify that undefined endpoints return HTTP 404.

    Requests that do not correspond to a registered
    application route must produce a missing-resource
    response.
    """

    response = client.get("/does-not-exist")

    assert response.status_code == 404
