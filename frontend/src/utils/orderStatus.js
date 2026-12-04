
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
