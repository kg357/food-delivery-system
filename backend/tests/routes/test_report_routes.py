import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.dependencies import get_current_user
from app.services import report_service


REPORT_URLS = [
    "/reports/revenue",
    "/reports/menu-items",
    "/reports/orders",
]


def empty_orders():
    return []


def empty_restaurants():
    return []


def mock_admin():
    return {
        "id": "admin1",
        "role": "admin",
        "active": True,
    }


@pytest.fixture
def report_api(monkeypatch):
    monkeypatch.setattr(
        report_service, "load_orders", empty_orders
    )
    monkeypatch.setattr(
        report_service, "load_restaurants", empty_restaurants
    )

    with TestClient(app) as client:
        try:
            yield client
        finally:
            app.dependency_overrides.pop(get_current_user, None)


@pytest.mark.parametrize("url", REPORT_URLS)
def test_admin_can_access_reports(report_api, url):
    app.dependency_overrides[get_current_user] = mock_admin

    response = report_api.get(url)

    assert response.status_code == 200


@pytest.mark.parametrize("url", REPORT_URLS)
@pytest.mark.parametrize("role", ["customer", "restaurant_owner"])
def test_non_admin_cannot_access_reports(report_api, url, role):

    def mock_user():
        return {
            "id": "user1",
            "role": role,
            "active": True,
        }

    app.dependency_overrides[get_current_user] = mock_user

    response = report_api.get(url)

    assert response.status_code == 403


@pytest.mark.parametrize("url", REPORT_URLS)
def test_unauthenticated_user_cannot_access_reports(report_api, url):
    response = report_api.get(url)

    assert response.status_code == 401


@pytest.mark.parametrize(
    "url, expected",
    [
        ("/reports/revenue", {"restaurants": []}),
        ("/reports/menu-items", {"items": []}),
        ("/reports/orders", {"status_counts": []}),
    ],
)
def test_empty_report_response(report_api, url, expected):
    app.dependency_overrides[get_current_user] = mock_admin

    response = report_api.get(url)

    assert response.status_code == 200
    assert response.json() == expected