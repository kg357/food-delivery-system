
import { getSession } from "../auth/session";

const API_BASE = "http://localhost:8000";

// Roles allowed to use each group of order endpoints.
const CUSTOMER_ROLES = ["customer"];
const STAFF_ROLES = ["restaurant_owner", "admin"];

// Make an authenticated request to an order endpoint.
//
// Customer endpoints are the default. Staff endpoints pass
// STAFF_ROLES so restaurant owners and admins can use them.
async function orderRequest(
    path,
    options = {},
    allowedRoles = CUSTOMER_ROLES
) {
    const session = getSession();

    if (!session || !allowedRoles.includes(session.role)) {
        throw new Error(
            allowedRoles === STAFF_ROLES
                ? "You must be signed in as a restaurant owner or admin."
                : "You must be signed in as a customer."
        );
    }

    const response = await fetch(`${API_BASE}${path}`, {
        ...options,
        headers: {
            Authorization: `Bearer ${session.token}`,
            ...options.headers,
        },
        cache: "no-store",
    });

    const data = await response.json().catch(() => null);

    if (!response.ok) {
        const detail = data?.detail;

        const message =
            typeof detail === "string"
                ? detail
                : Array.isArray(detail)
                    ? detail.map((error) => error.msg).join(", ")
                    : `Order request failed (${response.status})`;

        throw new Error(message);
    }

    return data;
}

// Convert the active shopping cart into an order.
export async function checkout() {
    const session = getSession();

    if (!session) {
        throw new Error("You must be signed in.");
    }

    return orderRequest(
        `/customers/${encodeURIComponent(session.id)}/checkout`,
        {
            method: "POST",
        }
    );
}

// Retrieve an individual order.
export async function getOrder(orderId) {
    return orderRequest(
        `/orders/${encodeURIComponent(orderId)}`
    );
}

// Retrieve the current status of an individual order.
//
// The request uses the signed-in customer's token, and the
// backend only returns the status of that customer's own orders.
export async function getOrderStatus(orderId) {
    return orderRequest(
        `/orders/${encodeURIComponent(orderId)}/status`
    );
}

// Retrieve the signed-in customer's order history.
export async function getOrderHistory() {
    const session = getSession();

    if (!session) {
        throw new Error("You must be signed in.");
    }

    return orderRequest(
        `/customers/${encodeURIComponent(session.id)}/orders`
    );
}

// Cancel one of the signed-in customer's orders.
//
// The backend decides whether the order can still be cancelled
// and returns an error message if it cannot.
export async function cancelOrder(orderId) {
    return orderRequest(
        `/orders/${encodeURIComponent(orderId)}/cancel`,
        {
            method: "POST",
        }
    );
}

// Retrieve the orders placed with a restaurant.
//
// Only the restaurant's owner or an admin may do this.
export async function getRestaurantOrders(restaurantId) {
    return orderRequest(
        `/restaurants/${encodeURIComponent(restaurantId)}/orders`,
        {},
        STAFF_ROLES
    );
}

// Change an order's status.
//
// The backend decides whether the change is allowed and
// returns an error message if it is not.
export async function updateOrderStatus(orderId, status) {
    return orderRequest(
        `/orders/${encodeURIComponent(orderId)}/status`,
        {
            method: "PATCH",
            headers: {
                "Content-Type": "application/json",
            },
            body: JSON.stringify({ status }),
        },
        STAFF_ROLES
    );
}

