
/**
 * Automated tests for the delivery API client.
 *
 * These tests verify:
 *     - Delivery creation requests.
 *     - Eligible driver retrieval.
 *     - Driver assignment requests.
 *     - Individual delivery retrieval.
 *     - Order-associated delivery retrieval.
 *     - Delivery status update requests.
 *     - Authentication and role restrictions.
 *     - Backend error propagation.
 *     - URL identifier encoding.
 *
 * Fetch requests are mocked so the tests do not require
 * a running backend or modify persistent application data.
 */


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
    assignDriver,
    createDelivery,
    getDelivery,
    getEligibleDrivers,
    getOrderDeliveries,
    updateDeliveryStatus,
} from "../api/deliveries";


// ============================================================
// Test Configuration
// ============================================================

const API_BASE = "http://localhost:8000";


// ============================================================
// Test Authentication
// ============================================================

/**
 * Create a synthetic JWT for frontend session testing.
 *
 * These tokens are not cryptographically signed and
 * are never submitted to a real backend.
 */
function createTestToken(overrides = {}) {

    const payload = {
        sub: "owner-1",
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


/**
 * Establish a frontend session for a test account.
 */
function signIn(role = "restaurant_owner") {

    const token = createTestToken({
        sub: `${role}-1`,
        role,
    });

    saveSession(token);

    return token;
}


// ============================================================
// Mock Response Utilities
// ============================================================

/**
 * Construct a mock JSON response from the backend.
 */
function jsonResponse(body, status = 200) {

    return {
        ok: status >= 200 && status < 300,
        status,
        json: async () => body,
    };
}


/**
 * Construct a representative delivery record.
 */
function makeDelivery(overrides = {}) {

    return {
        id: "delivery-1",
        order_id: "order-1",
        driver_id: null,
        status: "pending",
        created_at: "2026-12-04T18:00:00Z",
        updated_at: "2026-12-04T18:00:00Z",
        delivered_at: null,
        ...overrides,
    };
}


/**
 * Verify the common properties of an authenticated
 * delivery API request.
 */
function expectRequest(
    path,
    token,
    method = "GET",
    body = undefined
) {

    expect(fetch).toHaveBeenCalledTimes(1);

    const [url, options] = fetch.mock.calls[0];

    expect(url).toBe(`${API_BASE}${path}`);

    expect(options.method ?? "GET").toBe(method);

    expect(options.headers.Authorization).toBe(
        `Bearer ${token}`
    );

    expect(options.cache).toBe("no-store");

    if (body !== undefined) {

        expect(
            options.headers["Content-Type"]
        ).toBe("application/json");

        expect(
            JSON.parse(options.body)
        ).toEqual(body);

    } else {

        expect(options.body).toBeUndefined();
    }
}


// ============================================================
// Test Initialization and Cleanup
// ============================================================

beforeEach(() => {

    sessionStorage.clear();

    vi.stubGlobal("fetch", vi.fn());
});


afterEach(() => {

    vi.unstubAllGlobals();

    sessionStorage.clear();
});


// ============================================================
// Delivery Creation
// ============================================================

describe("Delivery creation API", () => {

    test("creates a delivery for the supplied order", async () => {

        const token = signIn();

        const delivery = makeDelivery();

        fetch.mockResolvedValue(
            jsonResponse(delivery, 201)
        );

        await expect(
            createDelivery("order-1")
        ).resolves.toEqual(delivery);

        expectRequest(
            "/deliveries",
            token,
            "POST",
            {
                order_id: "order-1",
            }
        );
    });


    test("allows an administrator to create a delivery", async () => {

        const token = signIn("admin");

        const delivery = makeDelivery();

        fetch.mockResolvedValue(
            jsonResponse(delivery, 201)
        );

        await expect(
            createDelivery("order-1")
        ).resolves.toEqual(delivery);

        expectRequest(
            "/deliveries",
            token,
            "POST",
            {
                order_id: "order-1",
            }
        );
    });


    test("preserves duplicate active delivery errors", async () => {

        signIn();

        fetch.mockResolvedValue(
            jsonResponse(
                {
                    detail:
                        "Order already has an active delivery",
                },
                409
            )
        );

        await expect(
            createDelivery("order-1")
        ).rejects.toThrow(
            "Order already has an active delivery"
        );
    });


    test("preserves order eligibility errors", async () => {

        signIn();

        fetch.mockResolvedValue(
            jsonResponse(
                {
                    detail:
                        "Order is not eligible for delivery creation",
                },
                400
            )
        );

        await expect(
            createDelivery("order-1")
        ).rejects.toThrow(
            "Order is not eligible for delivery creation"
        );
    });
});


// ============================================================
// Eligible Driver Retrieval
// ============================================================

describe("Eligible driver retrieval API", () => {

    test("retrieves eligible driver summaries", async () => {

        const token = signIn();

        const drivers = [
            {
                id: "driver-1",
                name: "Driver One",
            },
            {
                id: "driver-2",
                name: "Driver Two",
            },
        ];

        fetch.mockResolvedValue(
            jsonResponse(drivers)
        );

        await expect(
            getEligibleDrivers()
        ).resolves.toEqual(drivers);

        expectRequest(
            "/deliveries/drivers",
            token
        );
    });


    test("supports an empty eligible driver collection", async () => {

        signIn();

        fetch.mockResolvedValue(
            jsonResponse([])
        );

        await expect(
            getEligibleDrivers()
        ).resolves.toEqual([]);
    });


    test("allows administrator driver retrieval", async () => {

        const token = signIn("admin");

        fetch.mockResolvedValue(
            jsonResponse([])
        );

        await getEligibleDrivers();

        expectRequest(
            "/deliveries/drivers",
            token
        );
    });
});


// ============================================================
// Driver Assignment
// ============================================================

describe("Driver assignment API", () => {

    test("assigns a driver through the dedicated endpoint", async () => {

        const token = signIn();

        const delivery = makeDelivery({
            driver_id: "driver-1",
            status: "assigned",
        });

        fetch.mockResolvedValue(
            jsonResponse(delivery)
        );

        await expect(
            assignDriver(
                "delivery-1",
                "driver-1"
            )
        ).resolves.toEqual(delivery);

        expectRequest(
            "/deliveries/delivery-1/driver",
            token,
            "PATCH",
            {
                driver_id: "driver-1",
            }
        );
    });


    test("supports driver reassignment", async () => {

        const token = signIn();

        const delivery = makeDelivery({
            driver_id: "driver-2",
            status: "assigned",
        });

        fetch.mockResolvedValue(
            jsonResponse(delivery)
        );

        await expect(
            assignDriver(
                "delivery-1",
                "driver-2"
            )
        ).resolves.toEqual(delivery);

        expectRequest(
            "/deliveries/delivery-1/driver",
            token,
            "PATCH",
            {
                driver_id: "driver-2",
            }
        );
    });


    test.each([
        [
            404,
            "Driver not found",
        ],
        [
            400,
            "Driver account is inactive",
        ],
        [
            400,
            "Account does not have the driver role",
        ],
        [
            400,
            "Delivery is not eligible for driver assignment",
        ],
    ])(
        "preserves assignment error %i: %s",
        async (status, message) => {

            signIn();

            fetch.mockResolvedValue(
                jsonResponse(
                    {
                        detail: message,
                    },
                    status
                )
            );

            await expect(
                assignDriver(
                    "delivery-1",
                    "driver-1"
                )
            ).rejects.toThrow(message);
        }
    );
});


// ============================================================
// Individual Delivery Retrieval
// ============================================================

describe("Individual delivery retrieval API", () => {

    test.each([
        "customer",
        "restaurant_owner",
        "admin",
    ])(
        "allows delivery retrieval for %s",
        async (role) => {

            const token = signIn(role);

            const delivery = makeDelivery();

            fetch.mockResolvedValue(
                jsonResponse(delivery)
            );

            await expect(
                getDelivery("delivery-1")
            ).resolves.toEqual(delivery);

            expectRequest(
                "/deliveries/delivery-1",
                token
            );
        }
    );


    test("preserves missing delivery errors", async () => {

        signIn("customer");

        fetch.mockResolvedValue(
            jsonResponse(
                {
                    detail: "Delivery not found",
                },
                404
            )
        );

        await expect(
            getDelivery("missing-delivery")
        ).rejects.toThrow(
            "Delivery not found"
        );
    });
});


// ============================================================
// Order Delivery Retrieval
// ============================================================

describe("Order delivery retrieval API", () => {

    test.each([
        "customer",
        "restaurant_owner",
        "admin",
    ])(
        "allows order delivery retrieval for %s",
        async (role) => {

            const token = signIn(role);

            const deliveries = [
                makeDelivery({
                    id: "delivery-2",
                    status: "assigned",
                    driver_id: "driver-1",
                }),
                makeDelivery({
                    id: "delivery-1",
                    status: "cancelled",
                }),
            ];

            fetch.mockResolvedValue(
                jsonResponse(deliveries)
            );

            await expect(
                getOrderDeliveries("order-1")
            ).resolves.toEqual(deliveries);

            expectRequest(
                "/orders/order-1/deliveries",
                token
            );
        }
    );


    test("supports orders without deliveries", async () => {

        signIn("customer");

        fetch.mockResolvedValue(
            jsonResponse([])
        );

        await expect(
            getOrderDeliveries("order-1")
        ).resolves.toEqual([]);
    });


    test("preserves backend ownership errors", async () => {

        signIn("customer");

        const message =
            "You do not have permission to access deliveries for this order";

        fetch.mockResolvedValue(
            jsonResponse(
                {
                    detail: message,
                },
                403
            )
        );

        await expect(
            getOrderDeliveries("another-order")
        ).rejects.toThrow(message);
    });
});


// ============================================================
// Delivery Status Progression
// ============================================================

describe("Delivery status update API", () => {

    test.each([
        "out_for_delivery",
        "delivered",
        "cancelled",
    ])(
        "submits a delivery status update to %s",
        async (status) => {

            const token = signIn();

            const delivery = makeDelivery({
                driver_id: "driver-1",
                status,
            });

            fetch.mockResolvedValue(
                jsonResponse(delivery)
            );

            await expect(
                updateDeliveryStatus(
                    "delivery-1",
                    status
                )
            ).resolves.toEqual(delivery);

            expectRequest(
                "/deliveries/delivery-1",
                token,
                "PATCH",
                {
                    status,
                }
            );
        }
    );


    test("preserves driver availability conflicts", async () => {

        signIn();

        fetch.mockResolvedValue(
            jsonResponse(
                {
                    detail:
                        "Driver already has a delivery out for delivery",
                },
                409
            )
        );

        await expect(
            updateDeliveryStatus(
                "delivery-1",
                "out_for_delivery"
            )
        ).rejects.toThrow(
            "Driver already has a delivery out for delivery"
        );
    });


    test("preserves invalid dispatch errors", async () => {

        signIn();

        fetch.mockResolvedValue(
            jsonResponse(
                {
                    detail:
                        "Order must be ready before delivery dispatch",
                },
                400
            )
        );

        await expect(
            updateDeliveryStatus(
                "delivery-1",
                "out_for_delivery"
            )
        ).rejects.toThrow(
            "Order must be ready before delivery dispatch"
        );
    });
});


// ============================================================
// Authentication and Role Restrictions
// ============================================================

describe("Delivery API authentication", () => {

    const staffOperations = [
        [
            "delivery creation",
            () => createDelivery("order-1"),
        ],
        [
            "driver retrieval",
            () => getEligibleDrivers(),
        ],
        [
            "driver assignment",
            () => assignDriver(
                "delivery-1",
                "driver-1"
            ),
        ],
        [
            "status progression",
            () => updateDeliveryStatus(
                "delivery-1",
                "delivered"
            ),
        ],
    ];


    const readerOperations = [
        [
            "individual delivery retrieval",
            () => getDelivery("delivery-1"),
        ],
        [
            "order delivery retrieval",
            () => getOrderDeliveries("order-1"),
        ],
    ];


    test.each(staffOperations)(
        "rejects unauthenticated %s",
        async (_name, operation) => {

            await expect(
                operation()
            ).rejects.toThrow(
                "You must be signed in as a restaurant owner or admin."
            );

            expect(fetch).not.toHaveBeenCalled();
        }
    );


    test.each(staffOperations)(
        "rejects customer %s",
        async (_name, operation) => {

            signIn("customer");

            await expect(
                operation()
            ).rejects.toThrow(
                "You must be signed in as a restaurant owner or admin."
            );

            expect(fetch).not.toHaveBeenCalled();
        }
    );


    test.each(readerOperations)(
        "rejects unauthenticated %s",
        async (_name, operation) => {

            await expect(
                operation()
            ).rejects.toThrow(
                "You must be signed in to view deliveries."
            );

            expect(fetch).not.toHaveBeenCalled();
        }
    );
});


// ============================================================
// URL Identifier Encoding
// ============================================================

describe("Delivery API identifier encoding", () => {

    test("encodes delivery identifiers during retrieval", async () => {

        const token = signIn();

        fetch.mockResolvedValue(
            jsonResponse(makeDelivery())
        );

        await getDelivery("delivery/1 ?");

        expectRequest(
            "/deliveries/delivery%2F1%20%3F",
            token
        );
    });


    test("encodes order identifiers during retrieval", async () => {

        const token = signIn();

        fetch.mockResolvedValue(
            jsonResponse([])
        );

        await getOrderDeliveries("order/1 ?");

        expectRequest(
            "/orders/order%2F1%20%3F/deliveries",
            token
        );
    });


    test("encodes delivery identifiers during assignment", async () => {

        const token = signIn();

        fetch.mockResolvedValue(
            jsonResponse(makeDelivery())
        );

        await assignDriver(
            "delivery/1",
            "driver-1"
        );

        expectRequest(
            "/deliveries/delivery%2F1/driver",
            token,
            "PATCH",
            {
                driver_id: "driver-1",
            }
        );
    });


    test("encodes delivery identifiers during status updates", async () => {

        const token = signIn();

        fetch.mockResolvedValue(
            jsonResponse(makeDelivery())
        );

        await updateDeliveryStatus(
            "delivery/1",
            "cancelled"
        );

        expectRequest(
            "/deliveries/delivery%2F1",
            token,
            "PATCH",
            {
                status: "cancelled",
            }
        );
    });
});


// ============================================================
// General API Error Handling
// ============================================================

describe("Delivery API error handling", () => {

    test("combines backend validation messages", async () => {

        signIn();

        fetch.mockResolvedValue(
            jsonResponse(
                {
                    detail: [
                        {
                            msg: "Field required",
                        },
                        {
                            msg: "Invalid value",
                        },
                    ],
                },
                422
            )
        );

        await expect(
            createDelivery("")
        ).rejects.toThrow(
            "Field required, Invalid value"
        );
    });


    test("provides a fallback message for unknown errors", async () => {

        signIn();

        fetch.mockResolvedValue(
            jsonResponse({}, 500)
        );

        await expect(
            getEligibleDrivers()
        ).rejects.toThrow(
            "Delivery request failed (500)"
        );
    });


    test("handles an invalid JSON error response", async () => {

        signIn();

        fetch.mockResolvedValue({
            ok: false,
            status: 502,
            json: async () => {

                throw new SyntaxError("Invalid JSON");
            },
        });

        await expect(
            getEligibleDrivers()
        ).rejects.toThrow(
            "Delivery request failed (502)"
        );
    });


    test("propagates network errors", async () => {

        signIn();

        fetch.mockRejectedValue(
            new Error("Network unavailable")
        );

        await expect(
            getEligibleDrivers()
        ).rejects.toThrow(
            "Network unavailable"
        );
    });
});
