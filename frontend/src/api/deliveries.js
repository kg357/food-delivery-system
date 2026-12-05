
/**
 * API functions for delivery management and tracking.
 *
 * This module provides authenticated requests for:
 *     - Creating deliveries.
 *     - Retrieving eligible drivers.
 *     - Assigning and reassigning drivers.
 *     - Retrieving individual deliveries.
 *     - Retrieving deliveries associated with an order.
 *     - Updating delivery lifecycle statuses.
 *
 * Staff operations require an administrator or restaurant
 * owner session.
 *
 * Retrieval operations are also available to customers.
 *
 * Resource ownership and business-level validation remain
 * the responsibility of the backend.
 */


import { getSession } from "../auth/session";


// ============================================================
// API Configuration
// ============================================================

const API_BASE = "http://localhost:8000";

const STAFF_ROLES = [
    "restaurant_owner",
    "admin",
];

const READER_ROLES = [
    "customer",
    "restaurant_owner",
    "admin",
];


// ============================================================
// Authenticated Delivery Requests
// ============================================================

/**
 * Make an authenticated request to a delivery endpoint.
 *
 * @param {string} path - Backend endpoint path.
 * @param {object} options - Fetch request configuration.
 * @param {string[]} allowedRoles - Authorized account roles.
 * @returns {Promise<object|Array>} Parsed response data.
 *
 * The backend remains responsible for validating tokens,
 * account activation, resource ownership, and requested
 * delivery operations.
 */
async function deliveryRequest(
    path,
    options = {},
    allowedRoles = STAFF_ROLES
) {
    const session = getSession();

    // Reject requests from unsupported account roles
    // before contacting the backend.
    if (!session || !allowedRoles.includes(session.role)) {
        throw new Error(
            allowedRoles === STAFF_ROLES
                ? "You must be signed in as a restaurant owner or admin."
                : "You must be signed in to view deliveries."
        );
    }

    const response = await fetch(`${API_BASE}${path}`, {
        ...options,

        headers: {
            ...options.headers,
            Authorization: `Bearer ${session.token}`,
        },

        // Delivery information may change between requests.
        // Avoid returning a previously cached response.
        cache: "no-store",
    });

    const data = await response.json().catch(() => null);

    // Preserve meaningful backend error messages so the
    // interface can explain why an operation was rejected.
    if (!response.ok) {
        const detail = data?.detail;

        const message =
            typeof detail === "string"
                ? detail
                : Array.isArray(detail)
                    ? detail
                        .map((error) => error.msg)
                        .join(", ")
                    : `Delivery request failed (${response.status})`;

        throw new Error(message);
    }

    return data;
}


// ============================================================
// Delivery Creation
// ============================================================

/**
 * Create a delivery for an eligible order.
 *
 * @param {string} orderId - Associated order identifier.
 * @returns {Promise<object>} Newly created delivery.
 *
 * The backend generates the delivery identifier and
 * validates order eligibility and active delivery conflicts.
 */
export async function createDelivery(orderId) {
    return deliveryRequest(
        "/deliveries",
        {
            method: "POST",

            headers: {
                "Content-Type": "application/json",
            },

            body: JSON.stringify({
                order_id: orderId,
            }),
        }
    );
}


// ============================================================
// Driver Discovery
// ============================================================

/**
 * Retrieve active accounts eligible for driver assignment.
 *
 * @returns {Promise<Array>} Eligible driver summaries.
 *
 * The returned collection contains driver identifiers
 * and display names rather than private account information.
 *
 * Drivers who already have dispatched deliveries may still
 * receive queued assignments.
 */
export async function getEligibleDrivers() {
    return deliveryRequest(
        "/deliveries/drivers"
    );
}


// ============================================================
// Driver Assignment
// ============================================================

/**
 * Assign or reassign a driver to an existing delivery.
 *
 * @param {string} deliveryId - Delivery identifier.
 * @param {string} driverId - Driver account identifier.
 * @returns {Promise<object>} Updated delivery record.
 *
 * Assignment is handled through a dedicated endpoint
 * rather than the general delivery status endpoint.
 */
export async function assignDriver(
    deliveryId,
    driverId
) {
    return deliveryRequest(
        `/deliveries/${encodeURIComponent(deliveryId)}/driver`,
        {
            method: "PATCH",

            headers: {
                "Content-Type": "application/json",
            },

            body: JSON.stringify({
                driver_id: driverId,
            }),
        }
    );
}


// ============================================================
// Individual Delivery Retrieval
// ============================================================

/**
 * Retrieve an individual delivery.
 *
 * @param {string} deliveryId - Delivery identifier.
 * @returns {Promise<object>} Requested delivery record.
 *
 * Customers may retrieve only deliveries associated with
 * their own orders.
 *
 * Restaurant owners may retrieve only deliveries associated
 * with restaurants they own.
 */
export async function getDelivery(deliveryId) {
    return deliveryRequest(
        `/deliveries/${encodeURIComponent(deliveryId)}`,
        {},
        READER_ROLES
    );
}


// ============================================================
// Order Delivery Retrieval
// ============================================================

/**
 * Retrieve deliveries associated with an order.
 *
 * @param {string} orderId - Associated order identifier.
 * @returns {Promise<Array>} Active and historical deliveries.
 *
 * The backend returns delivery records chronologically
 * from newest to oldest.
 *
 * An order without deliveries returns an empty collection.
 */
export async function getOrderDeliveries(orderId) {
    return deliveryRequest(
        `/orders/${encodeURIComponent(orderId)}/deliveries`,
        {},
        READER_ROLES
    );
}


// ============================================================
// Delivery Status Updates
// ============================================================

/**
 * Update an existing delivery's lifecycle status.
 *
 * @param {string} deliveryId - Delivery identifier.
 * @param {string} status - Requested delivery status.
 * @returns {Promise<object>} Updated delivery record.
 *
 * Supported operations include dispatching, completing,
 * and cancelling deliveries.
 *
 * The backend validates transitions, driver eligibility,
 * driver availability, and associated order statuses.
 *
 * Dispatch and completion also synchronize the associated
 * order's lifecycle status.
 */
export async function updateDeliveryStatus(
    deliveryId,
    status
) {
    return deliveryRequest(
        `/deliveries/${encodeURIComponent(deliveryId)}`,
        {
            method: "PATCH",

            headers: {
                "Content-Type": "application/json",
            },

            body: JSON.stringify({
                status,
            }),
        }
    );
}
