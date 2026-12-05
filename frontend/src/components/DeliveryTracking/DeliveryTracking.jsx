
/**
 * Customer-facing delivery tracking component.
 *
 * This component provides:
 *     - Retrieval of deliveries associated with an order.
 *     - Current delivery status presentation.
 *     - Visual delivery lifecycle progression.
 *     - Delivery modification and completion timestamps.
 *     - Historical delivery records.
 *     - Manual tracking refresh.
 *     - Loading, empty, and error states.
 *
 * Delivery information is retrieved through the
 * authenticated order delivery endpoint.
 *
 * This component is read-only. Delivery creation,
 * driver assignment, and status modification are
 * handled by separate staff management components.
 */


import {
    useCallback,
    useEffect,
    useRef,
    useState,
} from "react";

import { getOrderDeliveries } from "../../api/deliveries";

import {
    DELIVERY_STATUS,
    formatDeliveryTimestamp,
    getCurrentDelivery,
} from "../../utils/deliveryStatus";

import DeliveryStatusBadge from
    "../DeliveryStatusBadge/DeliveryStatusBadge";

import "./DeliveryTracking.css";


// ============================================================
// Delivery Tracking Definitions
// ============================================================

// The normal successful delivery lifecycle.
//
// Cancellation is excluded because it represents an
// alternative terminal state rather than a successful
// progression stage.
const TRACKING_STAGES = [
    {
        status: DELIVERY_STATUS.PENDING,
        label: "Pending",
    },
    {
        status: DELIVERY_STATUS.ASSIGNED,
        label: "Assigned",
    },
    {
        status: DELIVERY_STATUS.OUT_FOR_DELIVERY,
        label: "On its way",
    },
    {
        status: DELIVERY_STATUS.DELIVERED,
        label: "Delivered",
    },
];


// Explanations shown alongside the current status.
const TRACKING_MESSAGES = {
    [DELIVERY_STATUS.PENDING]:
        "A delivery has been arranged for your order. " +
        "A driver has not yet been assigned.",

    [DELIVERY_STATUS.ASSIGNED]:
        "A driver has been assigned to your order. " +
        "Your delivery is awaiting dispatch.",

    [DELIVERY_STATUS.OUT_FOR_DELIVERY]:
        "Your order is on its way.",

    [DELIVERY_STATUS.DELIVERED]:
        "Your order has been successfully delivered.",

    [DELIVERY_STATUS.CANCELLED]:
        "This delivery was cancelled. " +
        "A replacement delivery may be arranged.",
};


// ============================================================
// Delivery Lifecycle Progress
// ============================================================

/**
 * Display the successful delivery lifecycle.
 *
 * @param {object} props - Component properties.
 * @param {string} props.status - Current delivery status.
 *
 * Earlier stages are marked as completed, the current
 * stage is highlighted, and later stages remain pending.
 *
 * Cancelled and unknown deliveries do not display a
 * successful lifecycle progression indicator.
 */
function DeliveryProgress({ status }) {

    const currentIndex = TRACKING_STAGES.findIndex(
        (stage) => stage.status === status
    );

    if (currentIndex === -1) {
        return null;
    }

    return (
        <ol
            className="delivery-progress"
            aria-label="Delivery progress"
        >
            {TRACKING_STAGES.map((stage, index) => {

                const completed = index < currentIndex;
                const current = index === currentIndex;

                const state = completed
                    ? "completed"
                    : current
                        ? "current"
                        : "upcoming";

                return (
                    <li
                        key={stage.status}
                        className={
                            `delivery-progress-stage ` +
                            `delivery-progress-${state}`
                        }
                        aria-current={
                            current ? "step" : undefined
                        }
                    >
                        <span
                            className="delivery-progress-marker"
                            aria-hidden="true"
                        >
                            {completed ? "✓" : index + 1}
                        </span>

                        <span
                            className="delivery-progress-label"
                        >
                            {stage.label}
                        </span>

                        <span
                            className="delivery-visually-hidden"
                        >
                            {completed
                                ? ", completed"
                                : current
                                    ? ", current stage"
                                    : ", upcoming"}
                        </span>
                    </li>
                );
            })}
        </ol>
    );
}


// ============================================================
// Historical Delivery Presentation
// ============================================================

/**
 * Display previous delivery records associated with
 * the current order.
 *
 * @param {object} props - Component properties.
 * @param {Array} props.deliveries - Historical records.
 */
function DeliveryHistory({ deliveries }) {

    if (deliveries.length === 0) {
        return null;
    }

    return (
        <div className="delivery-history">

            <h3>Previous delivery attempts</h3>

            <ul className="delivery-history-list">

                {deliveries.map((delivery) => {

                    const createdAt = formatDeliveryTimestamp(
                        delivery.created_at
                    );

                    const updatedAt = formatDeliveryTimestamp(
                        delivery.updated_at
                    );

                    return (
                        <li
                            key={delivery.id}
                            className="delivery-history-record"
                        >
                            <div
                                className="delivery-history-details"
                            >
                                <strong>Previous delivery</strong>

                                {createdAt && (
                                    <p>
                                        Created: {createdAt}
                                    </p>
                                )}

                                {updatedAt && (
                                    <p>
                                        Last updated: {updatedAt}
                                    </p>
                                )}
                            </div>

                            <DeliveryStatusBadge
                                status={delivery.status}
                            />
                        </li>
                    );
                })}
            </ul>
        </div>
    );
}


// ============================================================
// Delivery Tracking Component
// ============================================================

/**
 * Retrieve and display delivery tracking information
 * for an individual order.
 *
 * @param {object} props - Component properties.
 * @param {string} props.orderId - Associated order ID.
 * @param {Function} props.onRefresh - Optional callback
 *     used to refresh related order information.
 */
function DeliveryTracking({
    orderId,
    onRefresh,
}) {

    const [deliveries, setDeliveries] = useState([]);
    const [loading, setLoading] = useState(true);
    const [refreshing, setRefreshing] = useState(false);
    const [error, setError] = useState("");

    // Request identifiers prevent outdated responses
    // from replacing information for a different order.
    const requestId = useRef(0);


    // ========================================================
    // Delivery Retrieval
    // ========================================================

    const loadDeliveries = useCallback(async () => {

        const currentRequest = ++requestId.current;

        setRefreshing(true);
        setError("");

        try {

            const data = await getOrderDeliveries(
                orderId
            );

            // Ignore responses superseded by another
            // request or by component cleanup.
            if (currentRequest !== requestId.current) {
                return;
            }

            setDeliveries(data);

        } catch (err) {

            if (currentRequest === requestId.current) {
                setError(err.message);
            }

        } finally {

            if (currentRequest === requestId.current) {
                setLoading(false);
                setRefreshing(false);
            }
        }

    }, [orderId]);


    // ========================================================
    // Initial Loading and Order Changes
    // ========================================================

    useEffect(() => {

        setDeliveries([]);
        setLoading(true);

        loadDeliveries();

        return () => {

            // Invalidate any outstanding request when
            // the component is removed or the order
            // identifier changes.
            requestId.current += 1;
        };

    }, [loadDeliveries]);


    // ========================================================
    // Manual Tracking Refresh
    // ========================================================

    async function handleRefresh() {

        await loadDeliveries();

        // Refresh the parent order's status alongside
        // delivery tracking, when requested.
        if (onRefresh) {
            await onRefresh();
        }
    }


    // ========================================================
    // Current and Historical Delivery Selection
    // ========================================================

    const currentDelivery = getCurrentDelivery(
        deliveries
    );

    const previousDeliveries = deliveries.filter(
        (delivery) =>
            delivery.id !== currentDelivery?.id
    );

    const updatedAt = formatDeliveryTimestamp(
        currentDelivery?.updated_at
    );

    const deliveredAt = formatDeliveryTimestamp(
        currentDelivery?.delivered_at
    );

    const trackingMessage = currentDelivery
        ? TRACKING_MESSAGES[currentDelivery.status]
            ?? "The current delivery status is unavailable."
        : null;


    // ========================================================
    // Component Presentation
    // ========================================================

    return (
        <section
            className="delivery-tracking"
            aria-label="Delivery tracking"
            aria-busy={loading || refreshing}
        >
            <header className="delivery-tracking-header">

                <h2>Delivery Tracking</h2>

                <button
                    type="button"
                    className="delivery-tracking-refresh"
                    onClick={handleRefresh}
                    disabled={loading || refreshing}
                >
                    {refreshing
                        ? "Refreshing..."
                        : "Refresh tracking"}
                </button>
            </header>


            {/* Initial loading state */}
            {loading && (
                <p role="status">
                    Loading delivery information...
                </p>
            )}


            {/* Retrieval and refresh errors */}
            {error && (
                <p
                    role="alert"
                    className="delivery-tracking-error"
                >
                    Unable to load delivery information:{" "}
                    {error}
                </p>
            )}


            {/* Empty delivery state */}
            {!loading && !error && !currentDelivery && (
                <div className="delivery-tracking-empty">

                    <h3>No delivery arranged yet</h3>

                    <p>
                        Delivery information will appear
                        here once a delivery has been
                        created for your order.
                    </p>
                </div>
            )}


            {/* Current delivery */}
            {!loading && currentDelivery && (
                <div className="delivery-tracking-content">

                    <div className="delivery-tracking-status">

                        <DeliveryStatusBadge
                            status={currentDelivery.status}
                        />

                        <p>{trackingMessage}</p>
                    </div>

                    {error && (
                        <p
                            className="delivery-tracking-stale"
                        >
                            Showing previously retrieved
                            delivery information.
                        </p>
                    )}

                    <DeliveryProgress
                        status={currentDelivery.status}
                    />

                    <dl
                        className="delivery-tracking-timestamps"
                    >
                        {updatedAt && (
                            <div>
                                <dt>Last updated</dt>
                                <dd>{updatedAt}</dd>
                            </div>
                        )}

                        {currentDelivery.status ===
                            DELIVERY_STATUS.DELIVERED
                            && deliveredAt && (
                                <div>
                                    <dt>Delivered at</dt>
                                    <dd>{deliveredAt}</dd>
                                </div>
                        )}
                    </dl>

                    <DeliveryHistory
                        deliveries={previousDeliveries}
                    />
                </div>
            )}
        </section>
    );
}


export default DeliveryTracking;
