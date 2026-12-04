from app.repositories.order_repository import load_orders
from app.schemas.report import RestaurantRevenue, RevenueReport
from app.repositories.restaurant_repository import load_restaurants
from app.schemas.report import MenuItemPopularity, MenuItemReport
from app.schemas.report import OrderStatusCount, OrderStatusReport


def get_revenue_report():
    orders = load_orders()
    revenue_by_restaurant = {}
    restaurant_names = {}
    restaurants = []

    for restaurant in load_restaurants():
        restaurant_id = restaurant["id"]
        revenue_by_restaurant[restaurant_id] = 0
        restaurant_names[restaurant_id] = restaurant["name"]

    for order in orders:
        if order["status"] == "delivered":
            restaurant_id = order["restaurant_id"]

            if restaurant_id not in revenue_by_restaurant:
                revenue_by_restaurant[restaurant_id] = 0

            revenue_by_restaurant[restaurant_id] += order["total"]

            restaurant_snapshot = order.get("restaurant_snapshot")

            if restaurant_snapshot is not None:
                restaurant_names[restaurant_id] = restaurant_snapshot["name"]
            elif restaurant_id not in restaurant_names:
                restaurant_names[restaurant_id] = "Unknown Restaurant"

    for restaurant_id, revenue in revenue_by_restaurant.items():
        restaurant_revenue = RestaurantRevenue(
            restaurant_id=restaurant_id,
            restaurant_name=restaurant_names[restaurant_id],
            revenue=round(revenue, 2)
        )

        restaurants.append(restaurant_revenue)

    return RevenueReport(restaurants=restaurants)


def get_menu_item_report():
    orders = load_orders()
    quantity_by_item = {}
    item_names = {}
    items = []

    for order in orders:

        # Skip cancelled orders, as they do not contribute to item popularity
        if order["status"] == "cancelled":
            continue

        restaurant_id = order["restaurant_id"]

        for item in order["items"]:
            item_id = item["item_id"]
            # This ensures that items belonging to different restaurants are counted separately, even if they have identical item IDs
            key = (restaurant_id, item_id)  

            if key not in quantity_by_item:
                quantity_by_item[key] = 0

            quantity_by_item[key] += item["quantity"]
            item_names[key] = item["name"]

    for key, quantity in quantity_by_item.items():
        restaurant_id, item_id = key

        menu_item = MenuItemPopularity(
            item_id=item_id,
            item_name=item_names[key],
            restaurant_id=restaurant_id,
            quantity_ordered=quantity
        )

        items.append(menu_item)

    items.sort(
        key=lambda item: (
            -item.quantity_ordered,
            item.restaurant_id,
            item.item_id
        )
    )

    return MenuItemReport(items=items)


def get_order_status_report():
    orders = load_orders()
    count_by_status = {}
    status_counts = []

    for order in orders:
        status = order["status"]

        if status not in count_by_status:
            count_by_status[status] = 0

        count_by_status[status] += 1

    for status, count in count_by_status.items():
        status_count = OrderStatusCount(
            status=status,
            count=count
        )

        status_counts.append(status_count)

    return OrderStatusReport(status_counts=status_counts)