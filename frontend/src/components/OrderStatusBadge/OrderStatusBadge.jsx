
import {
    DEFAULT_ORDER_STATUS,
    formatOrderStatus,
} from "../../utils/orderStatus";

import "./OrderStatusBadge.css";

// Display an order's current status as a small coloured label.
function OrderStatusBadge({ status }) {
    const value = status || DEFAULT_ORDER_STATUS;

    return (
        <span
            className={`order-status-badge order-status-${value}`}
        >
            {formatOrderStatus(value)}
        </span>
    );
}

export default OrderStatusBadge;
