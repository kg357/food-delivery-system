
import {
    afterEach,
    beforeEach,
    describe,
    expect,
    test,
    vi,
} from "vitest";

import { saveSession } from "../auth/session";

import { cancelOrder } from "../api/orders";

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

describe("cancelOrder API call", () => {
    beforeEach(() => {
        vi.stubGlobal("fetch", vi.fn());
    });

    afterEach(() => {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    });

    test("sends a POST to the order's cancel endpoint with the token", async () => {
        const token = createTestToken();
        saveSession(token);

        fetch.mockResolvedValue(
            jsonResponse({ id: "order-1", status: "cancelled" })
        );

        const result = await cancelOrder("order-1");

        expect(result).toEqual({ id: "order-1", status: "cancelled" });

        const [url, options] = fetch.mock.calls[0];

        expect(url).toBe("http://localhost:8000/orders/order-1/cancel");
        expect(options.method).toBe("POST");
        expect(options.headers.Authorization).toBe(`Bearer ${token}`);
    });

    test("encodes the order id in the URL", async () => {
        saveSession(createTestToken());

        fetch.mockResolvedValue(
            jsonResponse({ id: "a/b", status: "cancelled" })
        );

        await cancelOrder("a/b");

        expect(fetch.mock.calls[0][0]).toBe(
            "http://localhost:8000/orders/a%2Fb/cancel"
        );
    });

    test("throws the backend's message when the order cannot be cancelled", async () => {
        saveSession(createTestToken());

        fetch.mockResolvedValue(
            jsonResponse(
                {
                    detail:
                        "Order cannot be cancelled because it is preparing",
                },
                409
            )
        );

        await expect(cancelOrder("order-1")).rejects.toThrow(
            "Order cannot be cancelled because it is preparing"
        );
    });

    test("throws a generic message when the backend gives no detail", async () => {
        saveSession(createTestToken());

        fetch.mockResolvedValue(jsonResponse(null, 500));

        await expect(cancelOrder("order-1")).rejects.toThrow(
            "Order request failed (500)"
        );
    });

    test("does not send a request when nobody is signed in", async () => {
        await expect(cancelOrder("order-1")).rejects.toThrow(
            "You must be signed in as a customer."
        );

        expect(fetch).not.toHaveBeenCalled();
    });

    test("does not send a request for a restaurant owner", async () => {
        saveSession(
            createTestToken({ sub: "owner1", role: "restaurant_owner" })
        );

        await expect(cancelOrder("order-1")).rejects.toThrow(
            "You must be signed in as a customer."
        );

        expect(fetch).not.toHaveBeenCalled();
    });
});
