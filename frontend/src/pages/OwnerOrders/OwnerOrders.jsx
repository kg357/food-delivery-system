
/**
 * Restaurant order management page.
 *
 * This page allows authorized restaurant owners and
 * administrators to manage restaurant orders and their
 * associated delivery records.
 *
 * Responsibilities:
 *     - Retrieve orders for the selected restaurant.
 *     - Display order details and current statuses.
 *     - Manage kitchen status progression.
 *     - Integrate delivery creation and management.
 *     - Synchronize displayed order and delivery statuses.
 *     - Provide role-appropriate navigation.
 *
 * Dispatch and completion are handled exclusively
 * through the delivery management component within
 * this interface.
 *
 * Backend authorization remains responsible for
 * determining whether a user can manage a restaurant.
 */


import {
    useCallback,
    useEffect,
    useRef,
    useState,
} from "react";

import {
    Link,
    useParams,
} from "react-router-dom";

import {
    getRestaurantOrders,
    updateOrderStatus,
} from "../../api/orders";

import OrderStatusBadge from
    "../../components/OrderStatusBadge/OrderStatusBadge";

import DeliveryManagement from
    "../../components/DeliveryManagement/DeliveryManagement";

import {
    STATUS_ACTION_LABELS,
    getNextStatuses,
} from "../../utils/orderStatus";

import "./OwnerOrders.css";


// ============================================================
// Order Presentation Utilities
// ============================================================

/**
 * Format a monetary amount for presentation.
 */
function formatPrice(amount) {

    return `$${Number(amount).toFixed(2)}`;
}


/**
 * Retrieve the order status transitions managed
 * directly by this page.
 *
 * Delivery dispatch and completion must instead
 * be performed through the delivery interface.
 *
 * This prevents the staff interface from bypassing
 * delivery creation and driver assignment requirements.
 */
function getKitchenNextStatuses(status) {

    return getNextStatuses(status).filter(
        (nextStatus) => (

            nextStatus !== "out_for_delivery"
            && nextStatus !== "delivered"
        )
    );
}


// ============================================================
// Restaurant Order Management
// ============================================================

/**
 * Render the restaurant order management page.
 *
 * @param {Object} props - Component properties.
 * @param {boolean} props.isAdmin - Whether the page
 *     is being accessed through an administrator route.
 */
function OwnerOrders({ isAdmin = false }) {

    const { id } = useParams();


    // ========================================================
    // Component State
    // ========================================================

    // Orders associated with the selected restaurant.
    const [orders, setOrders] = useState([]);

    // Restaurant order retrieval state.
    const [loading, setLoading] = useState(true);

    const [error, setError] = useState("");

    // Identifier of the order currently undergoing
    // a direct kitchen status update.
    const [updatingId, setUpdatingId] =
        useState(null);

    // Store individual order update failures.
    const [updateErrors, setUpdateErrors] =
        useState({});

    // Changing the refresh version recreates each
    // delivery management component and retrieves
    // the latest associated delivery information.
    const [refreshVersion, setRefreshVersion] =
        useState(0);

    // Prevent outdated restaurant retrieval requests
    // from replacing the currently displayed orders.
    const requestId = useRef(0);


    // ========================================================
    // Restaurant Order Retrieval
    // ========================================================

    /**
     * Retrieve the selected restaurant's orders.
     */
    const loadOrders = useCallback(async () => {

        const currentRequest = ++requestId.current;

        setLoading(true);

        setError("");

        try {

            const data = await getRestaurantOrders(id);

            // Ignore responses belonging to an
            // outdated restaurant retrieval request.
            if (currentRequest !== requestId.current) {

                return;
            }

            setOrders(data);

            setUpdateErrors({});

            // Refresh associated delivery components.
            setRefreshVersion(
                (previous) => previous + 1
            );

        } catch (err) {

            if (currentRequest !== requestId.current) {

                return;
            }

            setError(err.message);

        } finally {

            if (currentRequest === requestId.current) {

                setLoading(false);
            }
        }

    }, [id]);


    /**
     * Retrieve orders whenever the selected
     * restaurant changes.
     */
    useEffect(() => {

        setOrders([]);

        setUpdateErrors({});

        setUpdatingId(null);

        loadOrders();

        return () => {

            // Invalidate outstanding retrieval requests
            // when the selected restaurant changes.
            requestId.current += 1;
        };

    }, [loadOrders]);


    // ========================================================
    // Local Order Status Synchronization
    // ========================================================

    /**
     * Update the displayed status of one order.
     *
     * This function is shared between kitchen status
     * updates and successful delivery progression.
     *
     * It does not submit an additional backend request.
     * The responsible API operation must already have
     * completed successfully before invoking it.
     */
    const applyOrderStatus = useCallback(
        (orderId, newStatus) => {

            setOrders((previousOrders) =>

                previousOrders.map((order) => (

                    order.id === orderId

                        ? {
                            ...order,
                            status: newStatus,
                        }

                        : order
                ))
            );

        },
        []
    );


    // ========================================================
    // Kitchen Status Updates
    // ========================================================

    /**
     * Submit a direct order status update.
     *
     * Only kitchen progression and supported order
     * cancellation operations are handled here.
     *
     * Delivery dispatch and completion are managed
     * by the associated DeliveryManagement component.
     */
    async function handleUpdate(orderId, nextStatus) {

        const order = orders.find(
            (record) => record.id === orderId
        );

        // Do not submit an operation for an unknown
        // order or while another update is outstanding.
        if (!order || updatingId !== null) {

            return;
        }

        const allowedStatuses =
            getKitchenNextStatuses(order.status);

        // Prevent unsupported direct order progression.
        if (!allowedStatuses.includes(nextStatus)) {

            return;
        }

        setUpdatingId(orderId);

        // Clear the previous error for this order.
        setUpdateErrors((previous) => ({

            ...previous,

            [orderId]: "",
        }));

        try {

            const updatedOrder =
                await updateOrderStatus(
                    orderId,
                    nextStatus
                );

            applyOrderStatus(
                orderId,
                updatedOrder.status
            );

        } catch (err) {

            // Preserve the previous order status when
            // the backend rejects the requested update.
            setUpdateErrors((previous) => ({

                ...previous,

                [orderId]: err.message,
            }));

        } finally {

            setUpdatingId(null);
        }
    }


    // ========================================================
    // Role-Specific Navigation
    // ========================================================

    // Administrators return to their restaurant collection.
    // Restaurant owners return to their restaurant page.
    const backPath = isAdmin

        ? "/admin"

        : `/owner/restaurants/${id}`;


    const backLabel = isAdmin

        ? "← Back to Administrator Dashboard"

        : "← Back to Restaurant";


    // ========================================================
    // Page Presentation
    // ========================================================

    return (

        <main className="owner-orders-page">

            {/* ============================================
                Navigation
                ============================================ */}

            <Link to={backPath}>

                {backLabel}

            </Link>


            {/* ============================================
                Page Header
                ============================================ */}

            <header className="owner-orders-header">

                <h1>Restaurant Orders</h1>

                <button
                    className="owner-orders-refresh"
                    type="button"
                    onClick={loadOrders}
                    disabled={
                        loading
                        || updatingId !== null
                    }
                >

                    {loading

                        ? "Refreshing..."

                        : "Refresh orders"}

                </button>

            </header>


            <p className="owner-orders-subtitle">

                Manage kitchen progression, driver
                assignment, and delivery status for
                each restaurant order.

            </p>


            {/* ============================================
                Retrieval State
                ============================================ */}

            {loading && (

                <p>Loading orders...</p>
            )}


            {!loading && error && (

                <p
                    className="owner-orders-error"
                    role="alert"
                >

                    {error}

                </p>
            )}


            {!loading
                && !error
                && orders.length === 0
                && (

                    <div className="owner-orders-empty">

                        <h2>No orders yet</h2>

                        <p>

                            Customer orders will appear
                            here when they are placed.

                        </p>

                    </div>
                )}


            {/* ============================================
                Restaurant Order Collection
                ============================================ */}

            {!loading
                && !error
                && orders.length > 0
                && (

                    <div className="owner-orders-list">

                        {orders.map((order) => {

                            const nextStatuses =
                                getKitchenNextStatuses(
                                    order.status
                                );

                            return (

                                <article
                                    className="owner-order-card"
                                    key={order.id}
                                >

                                    {/* ====================
                                        Order Identification
                                        ==================== */}

                                    <div
                                        className="owner-order-header"
                                    >

                                        <div>

                                            <h2>Order</h2>

                                            <p
                                                className="owner-order-id"
                                            >

                                                {order.id}

                                            </p>

                                        </div>

                                        <strong>

                                            {formatPrice(
                                                order.total
                                            )}

                                        </strong>

                                    </div>


                                    {/* ====================
                                        Current Order Status
                                        ==================== */}

                                    <p>

                                        <strong>Status:</strong>

                                        {" "}

                                        <OrderStatusBadge
                                            status={order.status}
                                        />

                                    </p>


                                    {/* ====================
                                        Ordered Items
                                        ==================== */}

                                    <ul
                                        className="owner-order-items"
                                    >

                                        {order.items.map(
                                            (item) => (

                                                <li
                                                    key={item.item_id}
                                                >

                                                    {item.quantity}

                                                    {" × "}

                                                    {item.name}

                                                </li>
                                            )
                                        )}

                                    </ul>


                                    {/* ====================
                                        Kitchen Progression
                                        ==================== */}

                                    {nextStatuses.length > 0 && (

                                        <div
                                            className="owner-order-actions"
                                        >

                                            {nextStatuses.map(
                                                (nextStatus) => (

                                                    <button
                                                        className="owner-order-action"
                                                        key={nextStatus}
                                                        type="button"
                                                        disabled={
                                                            updatingId
                                                            !== null
                                                        }
                                                        onClick={() =>

                                                            handleUpdate(
                                                                order.id,
                                                                nextStatus
                                                            )
                                                        }
                                                    >

                                                    {STATUS_ACTION_LABELS[nextStatus]}

                                                    </button>
                                                )
                                            )}

                                        </div>
                                    )}


                                    {/* ====================
                                        Delivery Progression
                                        Guidance
                                        ==================== */}

                                    {order.status === "ready" && (

                                        <p
                                            className="owner-order-note"
                                        >

                                            Use delivery management
                                            below to dispatch this
                                            order.

                                        </p>
                                    )}


                                    {order.status ===
                                        "out_for_delivery"
                                        && (

                                            <p
                                                className="owner-order-note"
                                            >

                                                Complete the associated
                                                delivery to mark this
                                                order as delivered.

                                            </p>
                                        )}


                                    {/* ====================
                                        Terminal Order Status
                                        ==================== */}

                                    {(
                                        order.status === "delivered"
                                        || order.status === "cancelled"
                                    ) && (

                                        <p
                                            className="owner-order-note"
                                        >

                                            No further order status
                                            updates are available.

                                        </p>
                                    )}


                                    {/* ====================
                                        Order Update Errors
                                        ==================== */}

                                    {updateErrors[order.id] && (

                                        <p
                                            className="owner-order-error"
                                            role="alert"
                                        >

                                            {updateErrors[order.id]}

                                        </p>
                                    )}


                                    {/* ====================
                                        Associated Delivery
                                        Management
                                        ==================== */}

                                    <DeliveryManagement
                                        key={
                                            `${id}-${order.id}-${refreshVersion}`
                                        }
                                        orderId={order.id}
                                        orderStatus={order.status}
                                        onOrderStatusChange={
                                            applyOrderStatus
                                        }
                                    />

                                </article>
                            );
                        })}

                    </div>
                )}

        </main>
    );
}


export default OwnerOrders;
