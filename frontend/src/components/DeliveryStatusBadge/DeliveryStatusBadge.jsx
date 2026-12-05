
/**
 * Display a delivery's current lifecycle status.
 *
 * This component provides a consistent, reusable status
 * badge for customer tracking and staff delivery management.
 *
 * Status labels are obtained from the shared delivery
 * lifecycle utilities.
 *
 * This component is presentational and does not perform
 * API requests or modify delivery information.
 */


import {
    DELIVERY_STATUS,
    formatDeliveryStatus,
} from "../../utils/deliveryStatus";

import "./DeliveryStatusBadge.css";


// ============================================================
// Delivery Status Badge
// ============================================================

/**
 * Render a readable delivery status badge.
 *
 * @param {object} props - Component properties.
 * @param {string} props.status - Current delivery status.
 *
 * Unexpected status values use neutral styling rather
 * than being incorrectly presented as a known status.
 */
function DeliveryStatusBadge({ status }) {

    const supportedStatuses = Object.values(
        DELIVERY_STATUS
    );

    const classStatus = supportedStatuses.includes(status)
        ? status
        : "unknown";

    return (
        <span
            className={
                `delivery-status-badge ` +
                `delivery-status-${classStatus}`
            }
        >
            {formatDeliveryStatus(status)}
        </span>
    );
}


export default DeliveryStatusBadge;
