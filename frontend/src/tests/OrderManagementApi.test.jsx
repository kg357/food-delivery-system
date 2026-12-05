
import {
    afterEach,
    beforeEach,
    describe,
    expect,
    test,
    vi,
} from "vitest";

import { saveSession } from "../auth/session";

import {
    getRestaurantOrders,
    updateOrderStatus,
} from "../api/orders";

// Create a synthetic JWT for testing client-side parsing.
// These tokens are not cryptographically signed.
function createTestToken(overrides = {}) {
    const payload = {
        sub: "owner1",
        role: "restaurant_owner",
        exp: Math.floor(Date.now() / 1000) + 3600,
        ...overrides,
    };

    return [
        "test-header",
        btoa(JSON.stringify(payload)),
        "test-signature",
    ].join(".");
}

function jsonResponse(body, status = 200) {
    return {
        ok: status >= 200 && status < 300,
        status,
        json: async () => body,
    };
}

describe("Order management API calls", () => {
    beforeEach(() => {
        vi.stubGlobal("fetch", vi.fn());
    });

    afterEach(() => {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    });

    test("getRestaurantOrders requests the restaurant's orders with the token", async () => {
        const token = createTestToken();
        saveSession(token);

        fetch.mockResolvedValue(jsonResponse([{ id: "order-1" }]));

        const result = await getRestaurantOrders(7);

        expect(result).toEqual([{ id: "order-1" }]);

        const [url, options] = fetch.mock.calls[0];

        expect(url).toBe("http://localhost:8000/restaurants/7/orders");
        expect(options.headers.Authorization).toBe(`Bearer ${token}`);
    });

    test("updateOrderStatus sends a PATCH with the new status", async () => {
        const token = createTestToken();
        saveSession(token);

        fetch.mockResolvedValue(
            jsonResponse({ id: "order-1", status: "confirmed" })
        );

        const result = await updateOrderStatus("order-1", "confirmed");

        expect(result).toEqual({ id: "order-1", status: "confirmed" });

        const [url, options] = fetch.mock.calls[0];

        expect(url).toBe("http://localhost:8000/orders/order-1/status");
        expect(options.method).toBe("PATCH");
        expect(options.headers.Authorization).toBe(`Bearer ${token}`);
        expect(options.headers["Content-Type"]).toBe("application/json");
        expect(JSON.parse(options.body)).toEqual({ status: "confirmed" });
    });

    test("admins can use the order management calls", async () => {
        saveSession(createTestToken({ sub: "admin1", role: "admin" }));

        fetch.mockResolvedValue(jsonResponse([]));

        await expect(getRestaurantOrders(1)).resolves.toEqual([]);
    });

    test("throws the backend's message when a change is not allowed", async () => {
        saveSession(createTestToken());

        fetch.mockResolvedValue(
            jsonResponse(
                { detail: "Cannot change an order from placed to delivered" },
                409
            )
        );

        await expect(
            updateOrderStatus("order-1", "delivered")
        ).rejects.toThrow("Cannot change an order from placed to delivered");
    });

    test("throws the backend's message when access is denied", async () => {
        saveSession(createTestToken());

        fetch.mockResolvedValue(
            jsonResponse(
                { detail: "You do not have permission to view these orders." },
                403
            )
        );

        await expect(getRestaurantOrders(2)).rejects.toThrow(
            "You do not have permission to view these orders."
        );
    });

    test("does not send a request when nobody is signed in", async () => {
        await expect(getRestaurantOrders(1)).rejects.toThrow(
            "You must be signed in as a restaurant owner or admin."
        );

        expect(fetch).not.toHaveBeenCalled();
    });

    test("does not send a request for a customer account", async () => {
        saveSession(createTestToken({ sub: "customer1", role: "customer" }));

        await expect(
            updateOrderStatus("order-1", "confirmed")
        ).rejects.toThrow(
            "You must be signed in as a restaurant owner or admin."
        );

        expect(fetch).not.toHaveBeenCalled();
    });
});
