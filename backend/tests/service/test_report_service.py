from app.services import report_service


def empty_orders():
    return []


def empty_restaurants():
    return []


def test_revenue_report(monkeypatch):
    restaurants = [
        {"id": 1, "name": "Restaurant A"},
        {"id": 2, "name": "Restaurant B"},
        {"id": 3, "name": "Restaurant C"},
    ]

    orders = [
        {"restaurant_id": 1, "status": "delivered", "total": 20.0},
        {"restaurant_id": 1, "status": "delivered", "total": 30.0},
        {"restaurant_id": 2, "status": "delivered", "total": 15.0},
        {"restaurant_id": 1, "status": "cancelled", "total": 100.0},
        {"restaurant_id": 3, "status": "placed", "total": 40.0},
    ]

    def mock_load_orders():
        return orders

    def mock_load_restaurants():
        return restaurants

    monkeypatch.setattr(
        report_service, "load_orders", mock_load_orders
    )
    monkeypatch.setattr(
        report_service, "load_restaurants", mock_load_restaurants
    )

    report = report_service.get_revenue_report()

    revenues = {
        restaurant.restaurant_id: restaurant.revenue
        for restaurant in report.restaurants
    }

    assert revenues == {1: 50.0, 2: 15.0, 3: 0.0}


def test_revenue_report_no_orders(monkeypatch):
    restaurants = [
        {"id": 1, "name": "Restaurant A"}
    ]

    def mock_load_restaurants():
        return restaurants

    monkeypatch.setattr(
        report_service, "load_orders", empty_orders
    )
    monkeypatch.setattr(
        report_service, "load_restaurants", mock_load_restaurants
    )

    report = report_service.get_revenue_report()

    assert len(report.restaurants) == 1
    assert report.restaurants[0].revenue == 0.0


def test_revenue_report_empty_dataset(monkeypatch):
    monkeypatch.setattr(
        report_service, "load_orders", empty_orders
    )
    monkeypatch.setattr(
        report_service, "load_restaurants", empty_restaurants
    )

    report = report_service.get_revenue_report()

    assert report.restaurants == []


def test_menu_item_report(monkeypatch):
    orders = [
        {
            "restaurant_id": 1,
            "status": "delivered",
            "items": [
                {"item_id": "a", "name": "Burger", "quantity": 3},
                {"item_id": "b", "name": "Fries", "quantity": 2},
            ],
        },
        {
            "restaurant_id": 1,
            "status": "placed",
            "items": [
                {"item_id": "a", "name": "Burger", "quantity": 4},
            ],
        },
        {
            "restaurant_id": 1,
            "status": "cancelled",
            "items": [
                {"item_id": "b", "name": "Fries", "quantity": 100},
            ],
        },
    ]

    def mock_load_orders():
        return orders

    monkeypatch.setattr(
        report_service, "load_orders", mock_load_orders
    )

    report = report_service.get_menu_item_report()

    assert len(report.items) == 2

    assert report.items[0].item_name == "Burger"
    assert report.items[0].quantity_ordered == 7

    assert report.items[1].item_name == "Fries"
    assert report.items[1].quantity_ordered == 2


def test_menu_item_report_tie_handling(monkeypatch):
    orders = [
        {
            "restaurant_id": 2,
            "status": "delivered",
            "items": [
                {"item_id": "a", "name": "Pizza", "quantity": 5},
            ],
        },
        {
            "restaurant_id": 1,
            "status": "delivered",
            "items": [
                {"item_id": "b", "name": "Fries", "quantity": 5},
                {"item_id": "a", "name": "Burger", "quantity": 5},
            ],
        },
    ]

    def mock_load_orders():
        return orders

    monkeypatch.setattr(
        report_service, "load_orders", mock_load_orders
    )

    report = report_service.get_menu_item_report()

    assert [
        (item.restaurant_id, item.item_id)
        for item in report.items
    ] == [(1, "a"), (1, "b"), (2, "a")]


def test_menu_item_report_empty_dataset(monkeypatch):
    monkeypatch.setattr(
        report_service, "load_orders", empty_orders
    )

    report = report_service.get_menu_item_report()

    assert report.items == []


def test_order_status_report(monkeypatch):
    orders = [
        {"status": "delivered"},
        {"status": "delivered"},
        {"status": "placed"},
        {"status": "cancelled"},
    ]

    def mock_load_orders():
        return orders

    monkeypatch.setattr(
        report_service, "load_orders", mock_load_orders
    )

    report = report_service.get_order_status_report()

    counts = {
        entry.status: entry.count
        for entry in report.status_counts
    }

    assert counts == {
        "delivered": 2,
        "placed": 1,
        "cancelled": 1,
    }


def test_order_status_report_empty_dataset(monkeypatch):
    monkeypatch.setattr(
        report_service, "load_orders", empty_orders
    )

    report = report_service.get_order_status_report()

    assert report.status_counts == []