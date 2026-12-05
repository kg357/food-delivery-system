
import { useCallback, useEffect, useState } from "react";
import {
    Link,
    useLocation,
    useParams,
} from "react-router-dom";

import { getOrder, getOrderStatus } from "../../api/orders";
import OrderStatusBadge from "../../components/OrderStatusBadge/OrderStatusBadge";
import DeliveryTracking from
    "../../components/DeliveryTracking/DeliveryTracking";

import "./OrderConfirmation.css";

function formatPrice(amount) {
    return `$${Number(amount).toFixed(2)}`;
}

function OrderConfirmation() {
    const { orderId } = useParams();
    const location = useLocation();

    const [order, setOrder] = useState(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");

    // The latest status reported by the status endpoint.
    const [currentStatus, setCurrentStatus] = useState(null);
    const [statusError, setStatusError] = useState("");
    const [refreshingStatus, setRefreshingStatus] =
        useState(false);

    const justPlaced =
        location.state?.checkoutSuccess === true;

    // Ask the backend for the order's current status.
    const refreshStatus = useCallback(async () => {
        setRefreshingStatus(true);
        setStatusError("");

        try {
            const data = await getOrderStatus(orderId);

            setCurrentStatus(data?.status ?? null);
        } catch (err) {
            setStatusError(err.message);
        } finally {
            setRefreshingStatus(false);
        }
    }, [orderId]);

    // Load the current status whenever a different order is shown.
    useEffect(() => {
        setCurrentStatus(null);
        refreshStatus();
    }, [refreshStatus]);

    useEffect(() => {
        let active = true;

        async function loadOrder() {

            // Clear previous order information so it cannot
            // remain visible if the new retrieval fails.
            setOrder(null);

            setLoading(true);
            setError("");

            try {
                const data = await getOrder(orderId);

                if (active) {
                    setOrder(data);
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

        loadOrder();

        return () => {
            active = false;
        };
    }, [orderId]);

    if (loading) {
        return (
            <main className="order-confirmation">
                <p>Loading order details...</p>
            </main>
        );
    }

    if (!order) {
        return (
            <main className="order-confirmation">
                <h1>Order Details</h1>

                <p role="alert" className="order-error">
                    {error || "Unable to retrieve this order."}
                </p>

                <Link to="/restaurants">
                    Back to Restaurants
                </Link>
            </main>
        );
    }

    return (
        <main className="order-confirmation">
            <div className="confirmation-header">
                <h1>
                    {justPlaced
                        ? "Order Placed Successfully!"
                        : "Order Details"}
                </h1>

                {justPlaced && (
                    <p role="status">
                        Your order has been saved successfully.
                    </p>
                )}

                <p className="confirmation-order-id">
                    Order ID: {order.id}
                </p>
            </div>

            {/* ================================================
                Associated Delivery Tracking
                ================================================ */}

            <DeliveryTracking
                key={orderId}
                orderId={orderId}
                onRefresh={refreshStatus}
            />

            <section className="confirmation-card">
                <h2>Order Information</h2>

                <div className="confirmation-row">
                    <span>Restaurant ID</span>
                    <span>{order.restaurant_id}</span>
                </div>

                <div className="confirmation-row">
                    <span>Status</span>

                    <span className="confirmation-status">
                        <OrderStatusBadge
                            status={currentStatus ?? order.status}
                        />

                        <button
                            type="button"
                            className="confirmation-status-refresh"
                            onClick={refreshStatus}
                            disabled={refreshingStatus}
                        >
                            {refreshingStatus
                                ? "Refreshing..."
                                : "Refresh status"}
                        </button>
                    </span>
                </div>

                {statusError && (
                    <p
                        role="alert"
                        className="confirmation-status-error"
                    >
                        Unable to load the latest status:{" "}
                        {statusError}
                    </p>
                )}
            </section>

            <section className="confirmation-card">
                <h2>Items Ordered</h2>

                {order.items.map((item) => (
                    <article
                        className="confirmation-item"
                        key={item.item_id}
                    >
                        <div>
                            <h3>{item.name}</h3>

                            <p>{item.description}</p>

                            <p>
                                {item.quantity} ×{" "}
                                {formatPrice(item.unit_price)}
                            </p>
                        </div>

                        <strong>
                            {formatPrice(item.total_price)}
                        </strong>
                    </article>
                ))}
            </section>

            <section className="confirmation-card">
                <h2>Order Summary</h2>

                <div className="confirmation-row">
                    <span>Subtotal</span>
                    <span>
                        {formatPrice(order.subtotal)}
                    </span>
                </div>

                <div className="confirmation-row confirmation-total">
                    <strong>Total</strong>
                    <strong>
                        {formatPrice(order.total)}
                    </strong>
                </div>
            </section>

            <div className="confirmation-actions">
                <Link
                    to="/restaurants"
                    className="confirmation-primary"
                >
                    Browse Restaurants
                </Link>

                <Link
                    to="/cart"
                    className="confirmation-secondary"
                >
                    View Cart
                </Link>

                <Link
                    to="/orders"
                    className="confirmation-secondary"
                >
                    View Order History
                </Link>
            </div>
        </main>
    );
}

export default OrderConfirmation;
