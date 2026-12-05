
/**
 * Automated tests for customer delivery tracking.
 *
 * These tests verify:
 *     - Initial delivery retrieval.
 *     - Loading and empty delivery states.
 *     - Current delivery status presentation.
 *     - Successful lifecycle progression.
 *     - Cancelled delivery presentation.
 *     - Delivery timestamp presentation.
 *     - Historical delivery records.
 *     - Active delivery prioritization.
 *     - Manual tracking refresh.
 *     - Parent order refresh integration.
 *     - Retrieval error handling and recovery.
 *     - Protection against outdated responses.
 *     - Read-only customer presentation.
 *
 * The delivery API is mocked so the tests do not
 * require a running backend or authenticated session.
 */


import {
    beforeEach,
    describe,
    expect,
    test,
    vi,
} from "vitest";

import {
    act,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";

import userEvent from
    "@testing-library/user-event";

import DeliveryTracking from
    "../components/DeliveryTracking/DeliveryTracking";

import { getOrderDeliveries } from
    "../api/deliveries";


// ============================================================
// API Mocking
// ============================================================

vi.mock("../api/deliveries", () => ({

    getOrderDeliveries: vi.fn(),
}));


// ============================================================
// Test Data and Utilities
// ============================================================

const ORDER_ID = "order-1";

const CREATED_AT =
    "2026-12-04T18:00:00Z";

const UPDATED_AT =
    "2026-12-04T18:30:00Z";

const DELIVERED_AT =
    "2026-12-04T19:00:00Z";


/**
 * Construct a representative delivery record.
 */
function makeDelivery(overrides = {}) {

    return {
        id: "delivery-1",
        order_id: ORDER_ID,
        driver_id: null,
        status: "pending",
        created_at: CREATED_AT,
        updated_at: UPDATED_AT,
        delivered_at: null,
        ...overrides,
    };
}


/**
 * Construct an assigned delivery record.
 */
function makeAssignedDelivery(overrides = {}) {

    return makeDelivery({
        driver_id: "driver-1",
        status: "assigned",
        ...overrides,
    });
}


/**
 * Construct a dispatched delivery record.
 */
function makeDispatchedDelivery(overrides = {}) {

    return makeDelivery({
        driver_id: "driver-1",
        status: "out_for_delivery",
        ...overrides,
    });
}


/**
 * Construct a completed delivery record.
 */
function makeCompletedDelivery(overrides = {}) {

    return makeDelivery({
        driver_id: "driver-1",
        status: "delivered",
        updated_at: DELIVERED_AT,
        delivered_at: DELIVERED_AT,
        ...overrides,
    });
}


/**
 * Construct a cancelled delivery record.
 */
function makeCancelledDelivery(overrides = {}) {

    return makeDelivery({
        status: "cancelled",
        ...overrides,
    });
}


/**
 * Format an expected timestamp using the browser's
 * locale and time zone.
 *
 * Tests must not depend on the computer's configured
 * time zone or date formatting conventions.
 */
function expectedTimestamp(timestamp) {

    return new Date(timestamp).toLocaleString(
        undefined,
        {
            dateStyle: "medium",
            timeStyle: "short",
        }
    );
}


/**
 * Create a manually controlled promise for testing
 * outstanding and overlapping retrieval requests.
 */
function deferredPromise() {

    let resolve;
    let reject;

    const promise = new Promise(
        (resolvePromise, rejectPromise) => {

            resolve = resolvePromise;
            reject = rejectPromise;
        }
    );

    return {
        promise,
        resolve,
        reject,
    };
}


/**
 * Render the delivery tracking component with
 * a default associated order identifier.
 */
function renderTracking(props = {}) {

    return render(
        <DeliveryTracking
            orderId={ORDER_ID}
            {...props}
        />
    );
}


/**
 * Retrieve the current delivery's status container.
 *
 * Scoping queries to this container avoids confusion
 * between status badges, progress labels, and
 * historical delivery records.
 */
function getCurrentStatusContainer(container) {

    return within(
        container.querySelector(
            ".delivery-tracking-status"
        )
    );
}


// ============================================================
// Test Initialization
// ============================================================

beforeEach(() => {

    vi.resetAllMocks();

    // Orders have no associated deliveries unless
    // explicitly configured otherwise by a test.
    getOrderDeliveries.mockResolvedValue([]);
});


// ============================================================
// Initial Delivery Retrieval
// ============================================================

describe("Initial delivery tracking retrieval", () => {

    test("requests deliveries for the supplied order", async () => {

        renderTracking();

        await screen.findByText(
            "No delivery arranged yet"
        );

        expect(
            getOrderDeliveries
        ).toHaveBeenCalledWith(ORDER_ID);

        expect(
            getOrderDeliveries
        ).toHaveBeenCalledTimes(1);
    });


    test("uses the supplied order identifier", async () => {

        renderTracking({
            orderId: "another-order",
        });

        await screen.findByText(
            "No delivery arranged yet"
        );

        expect(
            getOrderDeliveries
        ).toHaveBeenCalledWith(
            "another-order"
        );
    });


    test("displays a delivery tracking heading", async () => {

        renderTracking();

        await screen.findByText(
            "No delivery arranged yet"
        );

        expect(
            screen.getByRole("heading", {
                name: "Delivery Tracking",
            })
        ).toBeInTheDocument();
    });
});


// ============================================================
// Loading State
// ============================================================

describe("Delivery tracking loading state", () => {

    test("displays a loading message during retrieval", async () => {

        const request = deferredPromise();

        getOrderDeliveries.mockReturnValueOnce(
            request.promise
        );

        renderTracking();

        expect(
            screen.getByText(
                "Loading delivery information..."
            )
        ).toBeInTheDocument();

        await act(async () => {

            request.resolve([]);
        });

        expect(
            screen.queryByText(
                "Loading delivery information..."
            )
        ).not.toBeInTheDocument();
    });


    test("disables refresh while initial retrieval is pending", async () => {

        const request = deferredPromise();

        getOrderDeliveries.mockReturnValueOnce(
            request.promise
        );

        renderTracking();

        expect(
            screen.getByRole("button", {
                name: "Refreshing...",
            })
        ).toBeDisabled();

        await act(async () => {

            request.resolve([]);
        });

        expect(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        ).toBeEnabled();
    });


    test("marks the tracking region as busy during retrieval", async () => {

        const request = deferredPromise();

        getOrderDeliveries.mockReturnValueOnce(
            request.promise
        );

        renderTracking();

        const region = screen.getByRole(
            "region",
            {
                name: "Delivery tracking",
            }
        );

        expect(region).toHaveAttribute(
            "aria-busy",
            "true"
        );

        await act(async () => {

            request.resolve([]);
        });

        expect(region).toHaveAttribute(
            "aria-busy",
            "false"
        );
    });
});


// ============================================================
// Empty Delivery Collection
// ============================================================

describe("Empty delivery tracking state", () => {

    test("explains when no delivery has been arranged", async () => {

        renderTracking();

        expect(
            await screen.findByText(
                "No delivery arranged yet"
            )
        ).toBeInTheDocument();

        expect(
            screen.getByText(
                /delivery information will appear here/i
            )
        ).toBeInTheDocument();
    });


    test("does not display lifecycle progress without a delivery", async () => {

        renderTracking();

        await screen.findByText(
            "No delivery arranged yet"
        );

        expect(
            screen.queryByRole("list", {
                name: "Delivery progress",
            })
        ).not.toBeInTheDocument();
    });


    test("does not display historical records without deliveries", async () => {

        renderTracking();

        await screen.findByText(
            "No delivery arranged yet"
        );

        expect(
            screen.queryByRole("heading", {
                name: "Previous delivery attempts",
            })
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Current Delivery Status Presentation
// ============================================================

describe("Current delivery status presentation", () => {

    test("displays a pending delivery", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        renderTracking();

        expect(
            await screen.findByText(
                "Awaiting driver assignment"
            )
        ).toBeInTheDocument();

        expect(
            screen.getByText(
                /a driver has not yet been assigned/i
            )
        ).toBeInTheDocument();
    });


    test("displays an assigned delivery", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        renderTracking();

        expect(
            await screen.findByText(
                "Driver assigned"
            )
        ).toBeInTheDocument();

        expect(
            screen.getByText(
                /delivery is awaiting dispatch/i
            )
        ).toBeInTheDocument();
    });


    test("displays a dispatched delivery", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDispatchedDelivery(),
        ]);

        renderTracking();

        expect(
            await screen.findByText(
                "Out for delivery"
            )
        ).toBeInTheDocument();

        expect(
            screen.getByText(
                "Your order is on its way."
            )
        ).toBeInTheDocument();
    });


    test("displays a completed delivery", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeCompletedDelivery(),
        ]);

        const { container } = renderTracking();

        await screen.findByText(
            "Your order has been successfully delivered."
        );

        expect(
            getCurrentStatusContainer(
                container
            ).getByText("Delivered")
        ).toBeInTheDocument();
    });


    test("displays a cancelled delivery", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeCancelledDelivery(),
        ]);

        renderTracking();

        expect(
            await screen.findByText(
                "Cancelled"
            )
        ).toBeInTheDocument();

        expect(
            screen.getByText(
                /this delivery was cancelled/i
            )
        ).toBeInTheDocument();
    });


    test("handles an unsupported delivery status", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDelivery({
                status: "unknown_status",
            }),
        ]);

        renderTracking();

        expect(
            await screen.findByText(
                "Unknown status"
            )
        ).toBeInTheDocument();

        expect(
            screen.getByText(
                "The current delivery status is unavailable."
            )
        ).toBeInTheDocument();
    });
});


// ============================================================
// Delivery Lifecycle Progress
// ============================================================

describe("Delivery lifecycle progress indicator", () => {

    test.each([
        ["pending", 0],
        ["assigned", 1],
        ["out_for_delivery", 2],
        ["delivered", 3],
    ])(
        "highlights the correct stage for %s",
        async (status, currentIndex) => {

            getOrderDeliveries.mockResolvedValue([
                makeDelivery({
                    status,
                    driver_id: "driver-1",
                }),
            ]);

            renderTracking();

            const progress = await screen.findByRole(
                "list",
                {
                    name: "Delivery progress",
                }
            );

            const stages = within(
                progress
            ).getAllByRole("listitem");

            expect(stages).toHaveLength(4);

            stages.forEach((stage, index) => {

                if (index < currentIndex) {

                    expect(stage).toHaveClass(
                        "delivery-progress-completed"
                    );

                } else if (index === currentIndex) {

                    expect(stage).toHaveClass(
                        "delivery-progress-current"
                    );

                    expect(stage).toHaveAttribute(
                        "aria-current",
                        "step"
                    );

                } else {

                    expect(stage).toHaveClass(
                        "delivery-progress-upcoming"
                    );
                }
            });
        }
    );


    test("presents lifecycle stages in the correct order", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDispatchedDelivery(),
        ]);

        renderTracking();

        const progress = await screen.findByRole(
            "list",
            {
                name: "Delivery progress",
            }
        );

        const stages = within(
            progress
        ).getAllByRole("listitem");

        expect(stages[0]).toHaveTextContent(
            "Pending"
        );

        expect(stages[1]).toHaveTextContent(
            "Assigned"
        );

        expect(stages[2]).toHaveTextContent(
            "On its way"
        );

        expect(stages[3]).toHaveTextContent(
            "Delivered"
        );
    });


    test("does not display successful progression for a cancelled delivery", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeCancelledDelivery(),
        ]);

        renderTracking();

        await screen.findByText("Cancelled");

        expect(
            screen.queryByRole("list", {
                name: "Delivery progress",
            })
        ).not.toBeInTheDocument();
    });


    test("does not infer progression from an unknown status", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDelivery({
                status: "unknown_status",
            }),
        ]);

        renderTracking();

        await screen.findByText(
            "The current delivery status is unavailable."
        );

        expect(
            screen.queryByRole("list", {
                name: "Delivery progress",
            })
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Delivery Timestamp Presentation
// ============================================================

describe("Delivery tracking timestamps", () => {

    test("displays the last modification timestamp", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        renderTracking();

        expect(
            await screen.findByText("Last updated")
        ).toBeInTheDocument();

        expect(
            screen.getByText(
                expectedTimestamp(UPDATED_AT)
            )
        ).toBeInTheDocument();
    });


    test("displays the completion timestamp for delivered orders", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeCompletedDelivery(),
        ]);

        renderTracking();

        const label = await screen.findByText(
            "Delivered at"
        );

        expect(label.parentElement).toHaveTextContent(
            expectedTimestamp(DELIVERED_AT)
        );
    });


    test("does not display a completion timestamp before delivery", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDispatchedDelivery(),
        ]);

        renderTracking();

        await screen.findByText(
            "Out for delivery"
        );

        expect(
            screen.queryByText("Delivered at")
        ).not.toBeInTheDocument();
    });


    test("does not display invalid timestamps", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeCompletedDelivery({
                updated_at: "invalid timestamp",
                delivered_at: "invalid timestamp",
            }),
        ]);

        renderTracking();

        await screen.findByText(
            "Your order has been successfully delivered."
        );

        expect(
            screen.queryByText("Last updated")
        ).not.toBeInTheDocument();

        expect(
            screen.queryByText("Delivered at")
        ).not.toBeInTheDocument();

        expect(
            screen.queryByText("Invalid Date")
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Current and Historical Delivery Selection
// ============================================================

describe("Delivery tracking history", () => {

    test("prioritizes an active delivery over a cancelled delivery", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeCancelledDelivery({
                id: "delivery-old",
            }),
            makeAssignedDelivery({
                id: "delivery-active",
            }),
        ]);

        const { container } = renderTracking();

        await screen.findByText(
            "Driver assigned"
        );

        expect(
            getCurrentStatusContainer(
                container
            ).getByText("Driver assigned")
        ).toBeInTheDocument();

        expect(
            screen.getByText("Cancelled")
        ).toBeInTheDocument();
    });


    test("displays previous delivery attempts", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery({
                id: "delivery-current",
            }),
            makeCancelledDelivery({
                id: "delivery-old",
            }),
        ]);

        renderTracking();

        expect(
            await screen.findByRole("heading", {
                name: "Previous delivery attempts",
            })
        ).toBeInTheDocument();

        expect(
            screen.getByText("Previous delivery")
        ).toBeInTheDocument();

        expect(
            screen.getByText("Cancelled")
        ).toBeInTheDocument();
    });


    test("selects the latest delivery when no active delivery exists", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeCompletedDelivery({
                id: "delivery-latest",
            }),
            makeCancelledDelivery({
                id: "delivery-old",
            }),
        ]);

        const { container } = renderTracking();

        await screen.findByText(
            "Your order has been successfully delivered."
        );

        expect(
            getCurrentStatusContainer(
                container
            ).getByText("Delivered")
        ).toBeInTheDocument();
    });


    test("excludes the current delivery from historical records", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery({
                id: "delivery-current",
            }),
            makeCancelledDelivery({
                id: "delivery-old-1",
            }),
            makeCancelledDelivery({
                id: "delivery-old-2",
            }),
        ]);

        renderTracking();

        await screen.findByRole("heading", {
            name: "Previous delivery attempts",
        });

        expect(
            screen.getAllByText("Previous delivery")
        ).toHaveLength(2);

        expect(
            screen.getAllByText("Cancelled")
        ).toHaveLength(2);
    });


    test("does not display an empty historical delivery section", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        renderTracking();

        await screen.findByText(
            "Driver assigned"
        );

        expect(
            screen.queryByRole("heading", {
                name: "Previous delivery attempts",
            })
        ).not.toBeInTheDocument();
    });


    test("displays creation information for previous deliveries", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery({
                id: "delivery-current",
            }),
            makeCancelledDelivery({
                id: "delivery-old",
            }),
        ]);

        renderTracking();

        expect(
            await screen.findByText(
                `Created: ${expectedTimestamp(CREATED_AT)}`
            )
        ).toBeInTheDocument();
    });
});


// ============================================================
// Manual Delivery Refresh
// ============================================================

describe("Manual delivery tracking refresh", () => {

    test("retrieves delivery information again when refreshed", async () => {

        const user = userEvent.setup();

        renderTracking();

        await screen.findByText(
            "No delivery arranged yet"
        );

        await user.click(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        );

        await waitFor(() => {

            expect(
                getOrderDeliveries
            ).toHaveBeenCalledTimes(2);
        });

        expect(
            getOrderDeliveries
        ).toHaveBeenLastCalledWith(
            ORDER_ID
        );
    });


    test("displays updated delivery information after refresh", async () => {

        const user = userEvent.setup();

        getOrderDeliveries
            .mockResolvedValueOnce([
                makeAssignedDelivery(),
            ])
            .mockResolvedValueOnce([
                makeDispatchedDelivery(),
            ]);

        renderTracking();

        await screen.findByText(
            "Driver assigned"
        );

        await user.click(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        );

        expect(
            await screen.findByText(
                "Out for delivery"
            )
        ).toBeInTheDocument();

        expect(
            screen.queryByText(
                "Driver assigned"
            )
        ).not.toBeInTheDocument();
    });


    test("detects a newly created delivery after refresh", async () => {

        const user = userEvent.setup();

        getOrderDeliveries
            .mockResolvedValueOnce([])
            .mockResolvedValueOnce([
                makeDelivery(),
            ]);

        renderTracking();

        await screen.findByText(
            "No delivery arranged yet"
        );

        await user.click(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        );

        expect(
            await screen.findByText(
                "Awaiting driver assignment"
            )
        ).toBeInTheDocument();

        expect(
            screen.queryByText(
                "No delivery arranged yet"
            )
        ).not.toBeInTheDocument();
    });


    test("disables the refresh button during a pending refresh", async () => {

        const user = userEvent.setup();

        const request = deferredPromise();

        getOrderDeliveries
            .mockResolvedValueOnce([])
            .mockReturnValueOnce(
                request.promise
            );

        renderTracking();

        await screen.findByText(
            "No delivery arranged yet"
        );

        await user.click(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        );

        expect(
            screen.getByRole("button", {
                name: "Refreshing...",
            })
        ).toBeDisabled();

        await act(async () => {

            request.resolve([
                makeAssignedDelivery(),
            ]);
        });

        expect(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        ).toBeEnabled();
    });


    test("invokes the parent refresh callback after manual refresh", async () => {

        const user = userEvent.setup();

        const onRefresh = vi.fn()
            .mockResolvedValue(undefined);

        renderTracking({
            onRefresh,
        });

        await screen.findByText(
            "No delivery arranged yet"
        );

        expect(
            onRefresh
        ).not.toHaveBeenCalled();

        await user.click(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        );

        await waitFor(() => {

            expect(
                onRefresh
            ).toHaveBeenCalledTimes(1);
        });
    });
});


// ============================================================
// Retrieval Errors and Recovery
// ============================================================

describe("Delivery tracking retrieval errors", () => {

    test("displays backend retrieval errors", async () => {

        getOrderDeliveries.mockRejectedValue(
            new Error(
                "You do not have permission to access this order."
            )
        );

        renderTracking();

        const alert = await screen.findByRole(
            "alert"
        );

        expect(alert).toHaveTextContent(
            "Unable to load delivery information"
        );

        expect(alert).toHaveTextContent(
            "You do not have permission to access this order."
        );
    });


    test("does not interpret a retrieval failure as an empty collection", async () => {

        getOrderDeliveries.mockRejectedValue(
            new Error("Network unavailable")
        );

        renderTracking();

        await screen.findByRole("alert");

        expect(
            screen.queryByText(
                "No delivery arranged yet"
            )
        ).not.toBeInTheDocument();
    });


    test("allows another retrieval attempt after an error", async () => {

        getOrderDeliveries.mockRejectedValue(
            new Error("Network unavailable")
        );

        renderTracking();

        await screen.findByRole("alert");

        expect(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        ).toBeEnabled();
    });


    test("clears retrieval errors after a successful refresh", async () => {

        const user = userEvent.setup();

        getOrderDeliveries
            .mockRejectedValueOnce(
                new Error("Network unavailable")
            )
            .mockResolvedValueOnce([
                makeAssignedDelivery(),
            ]);

        renderTracking();

        await screen.findByRole("alert");

        await user.click(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        );

        await screen.findByText(
            "Driver assigned"
        );

        expect(
            screen.queryByRole("alert")
        ).not.toBeInTheDocument();
    });


    test("retains previously retrieved information after refresh failure", async () => {

        const user = userEvent.setup();

        getOrderDeliveries
            .mockResolvedValueOnce([
                makeDispatchedDelivery(),
            ])
            .mockRejectedValueOnce(
                new Error("Network unavailable")
            );

        renderTracking();

        await screen.findByText(
            "Out for delivery"
        );

        await user.click(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        );

        expect(
            await screen.findByRole("alert")
        ).toHaveTextContent(
            "Network unavailable"
        );

        expect(
            screen.getByText(
                "Out for delivery"
            )
        ).toBeInTheDocument();

        expect(
            screen.getByText(
                /showing previously retrieved delivery information/i
            )
        ).toBeInTheDocument();
    });


    test("removes the stale information warning after recovery", async () => {

        const user = userEvent.setup();

        getOrderDeliveries
            .mockResolvedValueOnce([
                makeAssignedDelivery(),
            ])
            .mockRejectedValueOnce(
                new Error("Network unavailable")
            )
            .mockResolvedValueOnce([
                makeDispatchedDelivery(),
            ]);

        renderTracking();

        await screen.findByText(
            "Driver assigned"
        );

        await user.click(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        );

        await screen.findByRole("alert");

        await user.click(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        );

        await screen.findByText(
            "Out for delivery"
        );

        expect(
            screen.queryByRole("alert")
        ).not.toBeInTheDocument();

        expect(
            screen.queryByText(
                /showing previously retrieved delivery information/i
            )
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Order Changes and Outdated Responses
// ============================================================

describe("Delivery tracking order changes", () => {

    test("retrieves new delivery information when the order changes", async () => {

        getOrderDeliveries
            .mockResolvedValueOnce([
                makeAssignedDelivery(),
            ])
            .mockResolvedValueOnce([]);

        const { rerender } = renderTracking();

        await screen.findByText(
            "Driver assigned"
        );

        rerender(
            <DeliveryTracking
                orderId="another-order"
            />
        );

        await screen.findByText(
            "No delivery arranged yet"
        );

        expect(
            getOrderDeliveries
        ).toHaveBeenLastCalledWith(
            "another-order"
        );

        expect(
            screen.queryByText("Driver assigned")
        ).not.toBeInTheDocument();
    });


    test("ignores an outdated response from a previous order", async () => {

        const originalRequest = deferredPromise();

        getOrderDeliveries
            .mockReturnValueOnce(
                originalRequest.promise
            )
            .mockResolvedValueOnce([
                makeAssignedDelivery({
                    id: "delivery-new",
                    order_id: "another-order",
                }),
            ]);

        const { rerender } = renderTracking();

        rerender(
            <DeliveryTracking
                orderId="another-order"
            />
        );

        await screen.findByText(
            "Driver assigned"
        );

        await act(async () => {

            originalRequest.resolve([
                makeDispatchedDelivery({
                    id: "delivery-old",
                }),
            ]);
        });

        expect(
            screen.getByText("Driver assigned")
        ).toBeInTheDocument();

        expect(
            screen.queryByText("Out for delivery")
        ).not.toBeInTheDocument();
    });


    test("ignores an outdated error from a previous order", async () => {

        const originalRequest = deferredPromise();

        getOrderDeliveries
            .mockReturnValueOnce(
                originalRequest.promise
            )
            .mockResolvedValueOnce([
                makeAssignedDelivery({
                    order_id: "another-order",
                }),
            ]);

        const { rerender } = renderTracking();

        rerender(
            <DeliveryTracking
                orderId="another-order"
            />
        );

        await screen.findByText(
            "Driver assigned"
        );

        await act(async () => {

            originalRequest.reject(
                new Error("Previous order request failed")
            );
        });

        expect(
            screen.queryByRole("alert")
        ).not.toBeInTheDocument();

        expect(
            screen.getByText("Driver assigned")
        ).toBeInTheDocument();
    });
});


// ============================================================
// Customer Read-Only Presentation
// ============================================================

describe("Customer delivery tracking restrictions", () => {

    test.each([
        "pending",
        "assigned",
        "out_for_delivery",
        "delivered",
        "cancelled",
    ])(
        "does not expose staff management controls for %s",
        async (status) => {

            getOrderDeliveries.mockResolvedValue([
                makeDelivery({
                    status,
                    driver_id: "driver-1",
                }),
            ]);

            renderTracking();

            await screen.findByRole("button", {
                name: "Refresh tracking",
            });

            const buttons = screen.getAllByRole(
                "button"
            );

            expect(buttons).toHaveLength(1);

            expect(buttons[0]).toHaveTextContent(
                "Refresh tracking"
            );

            expect(
                screen.queryByRole("combobox")
            ).not.toBeInTheDocument();
        }
    );


    test("does not display internal driver identifiers", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery({
                driver_id: "private-driver-id",
            }),
        ]);

        renderTracking();

        await screen.findByText(
            "Driver assigned"
        );

        expect(
            screen.queryByText(
                "private-driver-id"
            )
        ).not.toBeInTheDocument();
    });


    test("does not display internal delivery identifiers", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery({
                id: "internal-delivery-id",
            }),
        ]);

        renderTracking();

        await screen.findByText(
            "Driver assigned"
        );

        expect(
            screen.queryByText(
                "internal-delivery-id"
            )
        ).not.toBeInTheDocument();
    });
});
