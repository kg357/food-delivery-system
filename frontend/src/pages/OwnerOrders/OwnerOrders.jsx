
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import {
    getRestaurantOrders,
    updateOrderStatus,
} from "../../api/orders";
import OrderStatusBadge from "../../components/OrderStatusBadge/OrderStatusBadge";
import {
    STATUS_ACTION_LABELS,
    getNextStatuses,
} from "../../utils/orderStatus";

import "./OwnerOrders.css";

function formatPrice(amount) {
    return `$${Number(amount).toFixed(2)}`;
}

// Lets a restaurant owner see their restaurant's orders and
// move each one to its next step.
function OwnerOrders() {
    const { id } = useParams();

    const [orders, setOrders] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");

    // The order currently being updated, and any update errors.
    const [updatingId, setUpdatingId] = useState(null);
    const [updateErrors, setUpdateErrors] = useState({});

    const loadOrders = useCallback(async () => {
        setError("");

        try {
            const data = await getRestaurantOrders(id);

            setOrders(data);
        } catch (err) {
            setError(err.message);
        } finally {
            setLoading(false);
        }
    }, [id]);

    useEffect(() => {
        setLoading(true);
        loadOrders();
    }, [loadOrders]);

    async function handleUpdate(order, newStatus) {
        setUpdatingId(order.id);
        setUpdateErrors((current) => ({
            ...current,
            [order.id]: "",
        }));

        try {
            const result = await updateOrderStatus(
                order.id,
                newStatus
            );

            setOrders((current) =>
                current.map((item) =>
                    item.id === order.id
                        ? { ...item, status: result.status }
                        : item
                )
            );
        } catch (err) {
            setUpdateErrors((current) => ({
                ...current,
                [order.id]: err.message,
            }));
        } finally {
            setUpdatingId(null);
        }
    }

    if (loading) {
        return (
            <main className="owner-orders-page">
                <p>Loading orders...</p>
            </main>
        );
    }

    return (
        <main className="owner-orders-page">
            <Link to={`/owner/restaurants/${id}`}>
                ← Back to Restaurant
            </Link>

            <header className="owner-orders-header">
                <h1>Restaurant Orders</h1>

                <button
                    type="button"
                    className="owner-orders-refresh"
                    onClick={loadOrders}
                >
                    Refresh orders
                </button>
            </header>

            <p className="owner-orders-subtitle">
                Update each order as it moves through your kitchen.
            </p>

            {error && (
                <p role="alert" className="owner-orders-error">
                    {error}
                </p>
            )}

            {!error && orders.length === 0 && (
                <section className="owner-orders-empty">
                    <h2>No orders yet</h2>

                    <p>
                        Orders placed with this restaurant will
                        appear here.
                    </p>
                </section>
            )}

            {!error && orders.length > 0 && (
                <div className="owner-orders-list">
                    {orders.map((order) => {
                        const nextStatuses = getNextStatuses(
                            order.status
                        );

                        return (
                            <article
                                key={order.id}
                                className="owner-order-card"
                            >
                                <div className="owner-order-header">
                                    <div>
                                        <h2>Order</h2>

                                        <p className="owner-order-id">
                                            {order.id}
                                        </p>
                                    </div>

                                    <strong>
                                        {formatPrice(order.total)}
                                    </strong>
                                </div>

                                <p>
                                    <strong>Status:</strong>{" "}
                                    <OrderStatusBadge
                                        status={order.status}
                                    />
                                </p>

                                <ul className="owner-order-items">
                                    {order.items.map((item) => (
                                        <li key={item.item_id}>
                                            {item.quantity} × {item.name}
                                        </li>
                                    ))}
                                </ul>

                                {updateErrors[order.id] && (
                                    <p
                                        role="alert"
                                        className="owner-orders-error"
                                    >
                                        {updateErrors[order.id]}
                                    </p>
                                )}

                                {nextStatuses.length > 0 ? (
                                    <div className="owner-order-actions">
                                        {nextStatuses.map((next) => (
                                            <button
                                                key={next}
                                                type="button"
                                                className={
                                                    next === "cancelled"
                                                        ? "owner-order-cancel"
                                                        : "owner-order-action"
                                                }
                                                disabled={
                                                    updatingId === order.id
                                                }
                                                onClick={() =>
                                                    handleUpdate(order, next)
                                                }
                                            >
                                                {STATUS_ACTION_LABELS[next]}
                                            </button>
                                        ))}
                                    </div>
                                ) : (
                                    <p className="owner-order-final">
                                        No further updates for this order.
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

export default OwnerOrders;
