
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { cancelOrder, getOrderHistory } from "../../api/orders";
import OrderStatusBadge from "../../components/OrderStatusBadge/OrderStatusBadge";
import { canCancelOrder } from "../../utils/orderStatus";

import "./OrderHistory.css";

function formatPrice(amount) {
    return `$${Number(amount).toFixed(2)}`;
}

function OrderHistory() {
    const [orders, setOrders] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [cancellingId, setCancellingId] = useState(null);
    const [cancelErrors, setCancelErrors] = useState({});

    useEffect(() => {
        let active = true;

        async function loadOrders() {
            try {
                const data = await getOrderHistory();

                if (active) {
                    setOrders(data);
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

        loadOrders();

        return () => {
            active = false;
        };
    }, []);

    // Cancel an order, then show its new status in the list.
    // If the backend refuses, the reason is shown on that order.
    async function handleCancel(orderId) {
        setCancellingId(orderId);

        setCancelErrors((current) => ({
            ...current,
            [orderId]: "",
        }));

        try {
            const result = await cancelOrder(orderId);

            setOrders((current) =>
                current.map((order) =>
                    order.id === orderId
                        ? { ...order, status: result.status }
                        : order
                )
            );
        } catch (err) {
            setCancelErrors((current) => ({
                ...current,
                [orderId]: err.message,
            }));
        } finally {
            setCancellingId(null);
        }
    }

    if (loading) {
        return (
            <main className="order-history-page">
                <p>Loading order history...</p>
            </main>
        );
    }

    return (
        <main className="order-history-page">
            <Link
                to="/restaurants"
                className="order-history-back"
            >
                ← Back to Restaurants
            </Link>

            <h1>My Orders</h1>

            <p className="order-history-subtitle">
                View your previous orders and their details.
            </p>

            {error && (
                <p className="order-history-error" role="alert">
                    {error}
                </p>
            )}

            {!error && orders.length === 0 && (
                <section className="order-history-empty">
                    <h2>No orders yet</h2>

                    <p>
                        Once you place an order, it will
                        appear here.
                    </p>

                    <Link
                        to="/restaurants"
                        className="order-history-primary"
                    >
                        Browse Restaurants
                    </Link>
                </section>
            )}

            {!error && orders.length > 0 && (
                <div className="order-history-list">
                    {orders.map((order) => {
                        const itemCount = order.items.reduce(
                            (count, item) =>
                                count + item.quantity,
                            0
                        );

                        return (
                            <article
                                key={order.id}
                                className="order-history-card"
                            >
                                <div className="order-history-header">
                                    <div>
                                        <h2>Order</h2>

                                        <p className="order-history-id">
                                            {order.id}
                                        </p>
                                    </div>

                                    <strong className="order-history-total">
                                        {formatPrice(order.total)}
                                    </strong>
                                </div>

                                <div className="order-history-information">
                                    <p>
                                        <strong>Restaurant ID:</strong>{" "}
                                        {order.restaurant_id}
                                    </p>

                                    <p>
                                        <strong>Items:</strong>{" "}
                                        {itemCount}
                                    </p>

                                    <p>
                                        <strong>Status:</strong>{" "}
                                        <OrderStatusBadge
                                            status={order.status}
                                        />
                                    </p>
                                </div>

                                <ul className="order-history-items">
                                    {order.items.map((item) => (
                                        <li key={item.item_id}>
                                            {item.quantity} × {item.name}
                                        </li>
                                    ))}
                                </ul>

                                <div className="order-history-actions">
                                    <Link
                                        to={`/orders/${encodeURIComponent(order.id)}`}
                                        className="order-history-details"
                                    >
                                        View Order Details
                                    </Link>

                                    {canCancelOrder(order.status) && (
                                        <button
                                            type="button"
                                            className="order-history-cancel"
                                            disabled={
                                                cancellingId === order.id
                                            }
                                            onClick={() =>
                                                handleCancel(order.id)
                                            }
                                        >
                                            {cancellingId === order.id
                                                ? "Cancelling..."
                                                : "Cancel Order"}
                                        </button>
                                    )}
                                </div>

                                {cancelErrors[order.id] && (
                                    <p
                                        className="order-history-cancel-error"
                                        role="alert"
                                    >
                                        {cancelErrors[order.id]}
                                    </p>
                                )}
                            </article>
                        );
                    })}
                </div>
            )}
        </main>
    );
}

export default OrderHistory;
