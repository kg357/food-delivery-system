
// Readable labels for each order status the backend supports.
//
// The keys must match the statuses defined by the backend in
// backend/app/core/order_status.py.
export const ORDER_STATUS_LABELS = {
    placed: "Placed",
    confirmed: "Confirmed",
    preparing: "Preparing",
    ready: "Ready",
    out_for_delivery: "Out for delivery",
    delivered: "Delivered",
    cancelled: "Cancelled",
};

// Orders without a status are treated as newly placed orders,
// matching how the backend reads older orders.
export const DEFAULT_ORDER_STATUS = "placed";

// Convert a status value into text suitable for display.
//
// Known statuses use their label. An unexpected status is still
// shown, with underscores replaced by spaces, instead of hiding
// information from the customer.
export function formatOrderStatus(status) {
    const value = status || DEFAULT_ORDER_STATUS;

    if (ORDER_STATUS_LABELS[value]) {
        return ORDER_STATUS_LABELS[value];
    }

    const text = String(value).replaceAll("_", " ");

    return text.charAt(0).toUpperCase() + text.slice(1);
}

// The statuses an order may move to next.
//
// This mirrors ALLOWED_TRANSITIONS in
// backend/app/core/order_status.py. The backend makes the
// final decision, so this is only used to decide which
// buttons to show.
export const ALLOWED_NEXT_STATUSES = {
    placed: ["confirmed", "cancelled"],
    confirmed: ["preparing", "cancelled"],
    preparing: ["ready"],
    ready: ["out_for_delivery"],
    out_for_delivery: ["delivered"],
    delivered: [],
    cancelled: [],
};

// Button text for moving an order to each status.
export const STATUS_ACTION_LABELS = {
    confirmed: "Confirm order",
    preparing: "Start preparing",
    ready: "Mark ready",
    out_for_delivery: "Out for delivery",
    delivered: "Mark delivered",
    cancelled: "Cancel order",
};

// Return the statuses an order can move to from its status.
export function getNextStatuses(status) {
    const value = status || DEFAULT_ORDER_STATUS;

    return ALLOWED_NEXT_STATUSES[value] || [];
}

// Return whether a customer can still cancel an order.
//
// Only orders that have not started being prepared can be
// cancelled. This is worked out from ALLOWED_NEXT_STATUSES so it
// agrees with the backend rules. The backend makes the final
// decision, so this is only used to decide whether to show the
// cancel button.
export function canCancelOrder(status) {
    return getNextStatuses(status).includes("cancelled");
}
