
/**
 * Delivery lifecycle definitions and presentation utilities.
 *
 * This module provides:
 *     - Supported delivery status constants.
 *     - Human-readable delivery status labels.
 *     - Active and terminal status classifications.
 *     - Delivery creation eligibility.
 *     - Driver assignment eligibility.
 *     - Available delivery lifecycle actions.
 *     - Active and current delivery selection.
 *
 * Status values must remain consistent with the backend
 * definitions in app/core/delivery_status.py.
 *
 * Frontend eligibility checks determine which controls
 * should be displayed. The backend remains responsible
 * for enforcing all authorization and business rules.
 */


// ============================================================
// Supported Delivery Statuses
// ============================================================

export const DELIVERY_STATUS = Object.freeze({
    PENDING: "pending",
    ASSIGNED: "assigned",
    OUT_FOR_DELIVERY: "out_for_delivery",
    DELIVERED: "delivered",
    CANCELLED: "cancelled",
});


// ============================================================
// Delivery Status Labels
// ============================================================

export const DELIVERY_STATUS_LABELS = Object.freeze({
    [DELIVERY_STATUS.PENDING]: "Awaiting driver assignment",
    [DELIVERY_STATUS.ASSIGNED]: "Driver assigned",
    [DELIVERY_STATUS.OUT_FOR_DELIVERY]: "Out for delivery",
    [DELIVERY_STATUS.DELIVERED]: "Delivered",
    [DELIVERY_STATUS.CANCELLED]: "Cancelled",
});


// ============================================================
// Delivery Status Classifications
// ============================================================

export const ACTIVE_DELIVERY_STATUSES = Object.freeze([
    DELIVERY_STATUS.PENDING,
    DELIVERY_STATUS.ASSIGNED,
    DELIVERY_STATUS.OUT_FOR_DELIVERY,
]);

export const TERMINAL_DELIVERY_STATUSES = Object.freeze([
    DELIVERY_STATUS.DELIVERED,
    DELIVERY_STATUS.CANCELLED,
]);

export const ASSIGNABLE_DELIVERY_STATUSES = Object.freeze([
    DELIVERY_STATUS.PENDING,
    DELIVERY_STATUS.ASSIGNED,
]);


// ============================================================
// Order Eligibility Requirements
// ============================================================

// Orders may receive a delivery before they are ready,
// allowing staff to arrange transportation in advance.
export const DELIVERY_ELIGIBLE_ORDER_STATUSES =
    Object.freeze([
        "confirmed",
        "preparing",
        "ready",
    ]);


// ============================================================
// Supported Delivery Status Updates
// ============================================================

// Assignment is intentionally excluded because it uses
// the dedicated driver assignment endpoint.
//
// Additional resource-specific requirements are applied
// separately when determining available actions.
export const ALLOWED_DELIVERY_STATUS_UPDATES =
    Object.freeze({
        [DELIVERY_STATUS.PENDING]: Object.freeze([
            DELIVERY_STATUS.CANCELLED,
        ]),

        [DELIVERY_STATUS.ASSIGNED]: Object.freeze([
            DELIVERY_STATUS.OUT_FOR_DELIVERY,
            DELIVERY_STATUS.CANCELLED,
        ]),

        [DELIVERY_STATUS.OUT_FOR_DELIVERY]: Object.freeze([
            DELIVERY_STATUS.DELIVERED,
        ]),

        [DELIVERY_STATUS.DELIVERED]: Object.freeze([]),

        [DELIVERY_STATUS.CANCELLED]: Object.freeze([]),
    });

export const DELIVERY_ACTION_LABELS = Object.freeze({
    [DELIVERY_STATUS.OUT_FOR_DELIVERY]: "Dispatch delivery",
    [DELIVERY_STATUS.DELIVERED]: "Complete delivery",
    [DELIVERY_STATUS.CANCELLED]: "Cancel delivery",
});


// ============================================================
// Delivery Status Presentation
// ============================================================

/**
 * Convert a delivery status into readable display text.
 *
 * @param {string} status - Stored delivery status.
 * @returns {string} Human-readable status label.
 *
 * Unexpected values are displayed in readable form
 * rather than incorrectly interpreted as pending.
 */
export function formatDeliveryStatus(status) {
    if (!status) {
        return "Unknown status";
    }

    if (Object.hasOwn(DELIVERY_STATUS_LABELS, status)) {
        return DELIVERY_STATUS_LABELS[status];
    }

    const text = String(status).replaceAll("_", " ");

    return text.charAt(0).toUpperCase() + text.slice(1);
}


// ============================================================
// Delivery Status Classification
// ============================================================

/**
 * Determine whether a delivery is currently active.
 *
 * @param {string} status - Delivery status.
 * @returns {boolean} Whether the delivery is active.
 */
export function isActiveDelivery(status) {
    return ACTIVE_DELIVERY_STATUSES.includes(status);
}


/**
 * Determine whether a delivery has reached a terminal state.
 *
 * @param {string} status - Delivery status.
 * @returns {boolean} Whether the delivery is terminal.
 */
export function isTerminalDelivery(status) {
    return TERMINAL_DELIVERY_STATUSES.includes(status);
}


// ============================================================
// Delivery Record Selection
// ============================================================

/**
 * Retrieve the active delivery associated with an order.
 *
 * @param {Array} deliveries - Associated delivery records.
 * @returns {object|null} Active delivery, if one exists.
 *
 * The backend permits at most one active delivery
 * for each order.
 */
export function getActiveDelivery(deliveries = []) {
    return deliveries.find(
        (delivery) => isActiveDelivery(delivery.status)
    ) ?? null;
}


/**
 * Determine which delivery should be displayed as current.
 *
 * @param {Array} deliveries - Associated delivery records.
 * @returns {object|null} Current or latest historical delivery.
 *
 * An active delivery takes priority over historical records.
 *
 * If no active delivery exists, the most recent historical
 * record is displayed.
 *
 * The backend returns records from newest to oldest.
 */
export function getCurrentDelivery(deliveries = []) {
    return getActiveDelivery(deliveries)
        ?? deliveries[0]
        ?? null;
}


// ============================================================
// Delivery Creation Eligibility
// ============================================================

/**
 * Determine whether an order can receive a new delivery.
 *
 * @param {string} orderStatus - Current order status.
 * @param {Array} deliveries - Associated delivery records.
 * @returns {boolean} Whether creation controls may be shown.
 *
 * Historical cancelled deliveries do not prevent an order
 * from receiving a replacement delivery.
 */
export function canCreateDelivery(
    orderStatus,
    deliveries = []
) {
    return (
        DELIVERY_ELIGIBLE_ORDER_STATUSES.includes(
            orderStatus
        )
        && !getActiveDelivery(deliveries)
    );
}


// ============================================================
// Driver Assignment Eligibility
// ============================================================

/**
 * Determine whether a delivery can receive a driver.
 *
 * @param {object} delivery - Existing delivery record.
 * @param {string} orderStatus - Associated order status.
 * @returns {boolean} Whether assignment controls may be shown.
 *
 * Drivers may be assigned or reassigned before dispatch,
 * provided the associated order remains eligible.
 */
export function canAssignDriver(
    delivery,
    orderStatus
) {
    if (!delivery) {
        return false;
    }

    return (
        ASSIGNABLE_DELIVERY_STATUSES.includes(
            delivery.status
        )
        && DELIVERY_ELIGIBLE_ORDER_STATUSES.includes(
            orderStatus
        )
    );
}


// ============================================================
// Delivery Lifecycle Actions
// ============================================================

/**
 * Retrieve available status update actions for a delivery.
 *
 * @param {object} delivery - Existing delivery record.
 * @param {string} orderStatus - Associated order status.
 * @returns {string[]} Permitted frontend status actions.
 *
 * Dispatch requires a ready order and assigned driver.
 *
 * Completion requires an associated order that is out
 * for delivery and an existing driver association.
 *
 * Driver account eligibility and availability cannot
 * be guaranteed by the frontend and are validated by
 * the backend when the operation is requested.
 */
export function getDeliveryStatusActions(
    delivery,
    orderStatus
) {
    if (!delivery) {
        return [];
    }

    const allowed = Object.hasOwn(
        ALLOWED_DELIVERY_STATUS_UPDATES,
        delivery.status
    )
        ? ALLOWED_DELIVERY_STATUS_UPDATES[delivery.status]
        : [];

    return allowed.filter((nextStatus) => {

        if (nextStatus === DELIVERY_STATUS.OUT_FOR_DELIVERY) {
            return (
                orderStatus === "ready"
                && Boolean(delivery.driver_id)
            );
        }

        if (nextStatus === DELIVERY_STATUS.DELIVERED) {
            return (
                orderStatus === "out_for_delivery"
                && Boolean(delivery.driver_id)
            );
        }

        // Cancellation does not require an eligible
        // order or assigned driver.
        return true;
    });
}


// ============================================================
// Associated Order Status Synchronization
// ============================================================

/**
 * Determine the order status resulting from a successful
 * delivery status update.
 *
 * @param {string} deliveryStatus - Updated delivery status.
 * @param {string} currentOrderStatus - Previous order status.
 * @returns {string} Associated order status.
 *
 * Use this only after a successful backend response.
 * It allows the interface to immediately reflect the
 * synchronized order status without waiting for a refresh.
 */
export function getSynchronizedOrderStatus(
    deliveryStatus,
    currentOrderStatus
) {
    if (deliveryStatus === DELIVERY_STATUS.OUT_FOR_DELIVERY) {
        return "out_for_delivery";
    }

    if (deliveryStatus === DELIVERY_STATUS.DELIVERED) {
        return "delivered";
    }

    return currentOrderStatus;
}


// ============================================================
// Delivery Timestamp Presentation
// ============================================================

/**
 * Convert a stored delivery timestamp into readable
 * local date and time information.
 *
 * @param {string|null|undefined} timestamp - Stored timestamp.
 * @returns {string|null} Formatted local date and time.
 *
 * Backend timestamps are stored in ISO 8601 format.
 *
 * The browser's locale and time zone determine how
 * valid timestamps are presented to the user.
 *
 * Missing or invalid timestamps return null rather
 * than displaying misleading delivery information.
 */
export function formatDeliveryTimestamp(timestamp) {

    if (
        typeof timestamp !== "string"
        || !timestamp.trim()
    ) {
        return null;
    }

    const date = new Date(timestamp);

    if (Number.isNaN(date.getTime())) {
        return null;
    }

    return date.toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
    });
}
