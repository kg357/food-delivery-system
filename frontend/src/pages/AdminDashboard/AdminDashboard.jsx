import { useEffect, useState } from "react";
import "./AdminDashboard.css";

import {
    getRevenueReport,
    getMenuItemReport,
    getOrderStatusReport,
} from "../../api/reports";

import LogoutButton from "../../components/LogoutButton/LogoutButton";

function AdminDashboard() {
    const [revenue, setRevenue] = useState([]);
    const [menuItems, setMenuItems] = useState([]);
    const [orderStatuses, setOrderStatuses] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");

    useEffect(() => {
        let active = true;

        async function loadReports() {
            try {
                const revenueData = await getRevenueReport();
                const menuItemData = await getMenuItemReport();
                const orderStatusData = await getOrderStatusReport();

                if (active) {
                    setRevenue(revenueData.restaurants);
                    setMenuItems(menuItemData.items);
                    setOrderStatuses(orderStatusData.status_counts);
                }
            } catch (err) {
                if (active) {
                    setError(err.message);
                }
            } finally {
                if (active) {
                    setLoading(false);
                }
            }
        }

        loadReports();

        return () => {
            active = false;
        };
    }, []);

    return (
        <main className="admin-dashboard">
            <LogoutButton />

            <h1>Administrator Dashboard</h1>
            <p>View business reports and order statistics.</p>

            {loading && <p>Loading reports...</p>}

            {error && <p role="alert">{error}</p>}

            {!loading && !error && (
                <>
                    <section>
                        <h2>Revenue by Restaurant</h2>

                        {revenue.length === 0 ? (
                            <p>No revenue data available.</p>
                        ) : (
                            <table>
                                <thead>
                                    <tr>
                                        <th>Restaurant ID</th>
                                        <th>Restaurant</th>
                                        <th>Revenue</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {revenue.map((restaurant) => (
                                        <tr key={restaurant.restaurant_id}>
                                            <td>{restaurant.restaurant_id}</td>
                                            <td>{restaurant.restaurant_name}</td>
                                            <td>${restaurant.revenue.toFixed(2)}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        )}
                    </section>

                    <section>
                        <h2>Most Ordered Menu Items</h2>

                        {menuItems.length === 0 ? (
                            <p>No menu item data available.</p>
                        ) : (
                            <table>
                                <thead>
                                    <tr>
                                        <th>Rank</th>
                                        <th>Menu Item</th>
                                        <th>Restaurant ID</th>
                                        <th>Quantity Ordered</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {menuItems.map((item, index) => (
                                        <tr key={`${item.restaurant_id}-${item.item_id}`}>
                                            <td>{index + 1}</td>
                                            <td>{item.item_name}</td>
                                            <td>{item.restaurant_id}</td>
                                            <td>{item.quantity_ordered}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        )}
                    </section>

                    <section>
                        <h2>Order Statistics</h2>

                        {orderStatuses.length === 0 ? (
                            <p>No order statistics available.</p>
                        ) : (
                            <table>
                                <thead>
                                    <tr>
                                        <th>Order Status</th>
                                        <th>Count</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {orderStatuses.map((order) => (
                                        <tr key={order.status}>
                                            <td>{order.status}</td>
                                            <td>{order.count}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        )}
                    </section>
                </>
            )}
        </main>
    );
}

export default AdminDashboard;