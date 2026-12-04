
import {
    afterEach,
    beforeEach,
    describe,
    expect,
    test,
    vi,
} from "vitest";

import { saveSession } from "../auth/session";
import { getOrderStatus } from "../api/orders";

// Create a synthetic JWT for testing client-side parsing.
// These tokens are not cryptographically signed.
function createTestToken(overrides = {}) {
    const payload = {
        sub: "customer1",
        role: "customer",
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

describe("getOrderStatus API call", () => {
    beforeEach(() => {
        vi.stubGlobal("fetch", vi.fn());
    });

    afterEach(() => {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    });

    test("requests the status endpoint with the session token", async () => {
        const token = createTestToken();
        saveSession(token);

        fetch.mockResolvedValue(
            jsonResponse({ id: "order-1", status: "preparing" })
        );

        const result = await getOrderStatus("order-1");

        expect(result).toEqual({
            id: "order-1",
            status: "preparing",
        });

        const [url, options] = fetch.mock.calls[0];

        expect(url).toBe(
            "http://localhost:8000/orders/order-1/status"
        );
        expect(options.headers.Authorization).toBe(
            `Bearer ${token}`
        );
    });

    test("encodes the order identifier in the URL", async () => {
        saveSession(createTestToken());

        fetch.mockResolvedValue(
            jsonResponse({ id: "a/b", status: "placed" })
        );

        await getOrderStatus("a/b");

        expect(fetch.mock.calls[0][0]).toBe(
            "http://localhost:8000/orders/a%2Fb/status"
        );
    });

    test("throws the backend's message when access is denied", async () => {
        saveSession(createTestToken());

        fetch.mockResolvedValue(
            jsonResponse(
                {
                    detail:
                        "You do not have permission to access this order.",
                },
                403
            )
        );

        await expect(getOrderStatus("order-2")).rejects.toThrow(
            "You do not have permission to access this order."
        );
    });

    test("throws the backend's message when the order is missing", async () => {
        saveSession(createTestToken());

        fetch.mockResolvedValue(
            jsonResponse({ detail: "Order not found" }, 404)
        );

        await expect(getOrderStatus("nope")).rejects.toThrow(
            "Order not found"
        );
    });

    test("does not send a request when nobody is signed in", async () => {
        await expect(getOrderStatus("order-1")).rejects.toThrow(
            "You must be signed in as a customer."
        );

        expect(fetch).not.toHaveBeenCalled();
    });

    test("does not send a request for a non-customer account", async () => {
        saveSession(createTestToken({ role: "restaurant_owner" }));

        await expect(getOrderStatus("order-1")).rejects.toThrow(
            "You must be signed in as a customer."
        );

        expect(fetch).not.toHaveBeenCalled();
    });
});
