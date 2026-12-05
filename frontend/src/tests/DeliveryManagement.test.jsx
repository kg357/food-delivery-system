
/**
 * Automated tests for staff delivery management.
 *
 * These tests verify:
 *     - Initial delivery retrieval.
 *     - Loading and empty delivery states.
 *     - Delivery creation and replacement.
 *     - Eligible driver discovery.
 *     - Driver assignment and reassignment.
 *     - Delivery dispatch and completion.
 *     - Delivery cancellation confirmation.
 *     - Associated order status synchronization.
 *     - Historical delivery presentation.
 *     - Backend error handling and recovery.
 *     - Pending operation restrictions.
 *     - Protection against outdated retrieval responses.
 *
 * The delivery API is mocked so the tests do not
 * require authentication or a running backend.
 *
 * Backend authorization and persistence are verified
 * separately by the Python test suite.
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

import DeliveryManagement from
    "../components/DeliveryManagement/DeliveryManagement";

import {
    assignDriver,
    createDelivery,
    getEligibleDrivers,
    getOrderDeliveries,
    updateDeliveryStatus,
} from "../api/deliveries";


// ============================================================
// API Mocking
// ============================================================

vi.mock("../api/deliveries", () => ({

    assignDriver: vi.fn(),
    createDelivery: vi.fn(),
    getEligibleDrivers: vi.fn(),
    getOrderDeliveries: vi.fn(),
    updateDeliveryStatus: vi.fn(),
}));


// ============================================================
// Test Configuration
// ============================================================

const ORDER_ID = "order-1";

const DELIVERY_ID = "delivery-1";

const CREATED_AT =
    "2026-12-04T18:00:00Z";

const UPDATED_AT =
    "2026-12-04T18:30:00Z";

const DELIVERED_AT =
    "2026-12-04T19:00:00Z";

const DRIVERS = [
    {
        id: "driver-1",
        name: "Driver One",
    },
    {
        id: "driver-2",
        name: "Driver Two",
    },
];


// ============================================================
// Delivery Test Data
// ============================================================

/**
 * Construct a representative pending delivery.
 */
function makeDelivery(overrides = {}) {

    return {
        id: DELIVERY_ID,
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
 * Construct an assigned delivery.
 */
function makeAssignedDelivery(overrides = {}) {

    return makeDelivery({
        driver_id: "driver-1",
        status: "assigned",
        ...overrides,
    });
}


/**
 * Construct a dispatched delivery.
 */
function makeDispatchedDelivery(overrides = {}) {

    return makeDelivery({
        driver_id: "driver-1",
        status: "out_for_delivery",
        ...overrides,
    });
}


/**
 * Construct a completed delivery.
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
 * Construct a cancelled delivery.
 */
function makeCancelledDelivery(overrides = {}) {

    return makeDelivery({
        status: "cancelled",
        ...overrides,
    });
}


// ============================================================
// Test Utilities
// ============================================================

/**
 * Render delivery management using representative
 * order information and an optional parent callback.
 */
function renderManagement(props = {}) {

    const onOrderStatusChange = vi.fn();

    const component = render(
        <DeliveryManagement
            orderId={ORDER_ID}
            orderStatus="ready"
            onOrderStatusChange={
                onOrderStatusChange
            }
            {...props}
        />
    );

    return {
        ...component,
        onOrderStatusChange,
    };
}


/**
 * Construct a manually controlled asynchronous request.
 *
 * This allows tests to inspect component behaviour
 * while a backend operation remains outstanding.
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
 * Format an expected timestamp using the test
 * environment's locale and time zone.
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
 * Retrieve the delivery management region.
 */
function managementRegion() {

    return within(
        screen.getByRole("region", {
            name: "Delivery management",
        })
    );
}


/**
 * Wait for eligible drivers to finish loading.
 */
async function waitForDrivers() {

    await screen.findByRole("option", {
        name: "Driver One",
    });

    await waitFor(() => {

        expect(
            screen.getByRole("combobox", {
                name: "Select driver",
            })
        ).toBeEnabled();
    });
}


// ============================================================
// Test Initialization
// ============================================================

beforeEach(() => {

    vi.resetAllMocks();

    // Orders have no deliveries unless a test
    // explicitly configures associated records.
    getOrderDeliveries.mockResolvedValue([]);

    // Two eligible drivers are available by default.
    getEligibleDrivers.mockResolvedValue(DRIVERS);
});


// ============================================================
// Initial Delivery Retrieval
// ============================================================

describe("Initial delivery management retrieval", () => {

    test("retrieves deliveries for the associated order", async () => {

        renderManagement();

        await screen.findByRole("button", {
            name: "Create delivery",
        });

        expect(
            getOrderDeliveries
        ).toHaveBeenCalledWith(ORDER_ID);

        expect(
            getOrderDeliveries
        ).toHaveBeenCalledTimes(1);
    });


    test("uses the supplied order identifier", async () => {

        renderManagement({
            orderId: "another-order",
        });

        await screen.findByRole("button", {
            name: "Create delivery",
        });

        expect(
            getOrderDeliveries
        ).toHaveBeenCalledWith(
            "another-order"
        );
    });


    test("does not request drivers before a delivery exists", async () => {

        renderManagement();

        await screen.findByRole("button", {
            name: "Create delivery",
        });

        expect(
            getEligibleDrivers
        ).not.toHaveBeenCalled();
    });


    test("displays the stored delivery identifier", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        renderManagement();

        expect(
            await screen.findByText(
                DELIVERY_ID
            )
        ).toBeInTheDocument();
    });
});


// ============================================================
// Loading State
// ============================================================

describe("Delivery management loading state", () => {

    test("displays a loading message during retrieval", async () => {

        const request = deferredPromise();

        getOrderDeliveries.mockReturnValue(
            request.promise
        );

        renderManagement();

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


    test("does not display creation controls before retrieval completes", async () => {

        const request = deferredPromise();

        getOrderDeliveries.mockReturnValue(
            request.promise
        );

        renderManagement();

        expect(
            screen.queryByRole("button", {
                name: "Create delivery",
            })
        ).not.toBeInTheDocument();

        await act(async () => {

            request.resolve([]);
        });

        expect(
            screen.getByRole("button", {
                name: "Create delivery",
            })
        ).toBeEnabled();
    });


    test("disables refresh during initial retrieval", async () => {

        const request = deferredPromise();

        getOrderDeliveries.mockReturnValue(
            request.promise
        );

        renderManagement();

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
                name: "Refresh delivery",
            })
        ).toBeEnabled();
    });
});


// ============================================================
// Delivery Creation Eligibility
// ============================================================

describe("Delivery creation controls", () => {

    test.each([
        "confirmed",
        "preparing",
        "ready",
    ])(
        "allows delivery creation when the order is %s",
        async (orderStatus) => {

            renderManagement({
                orderStatus,
            });

            expect(
                await screen.findByRole("button", {
                    name: "Create delivery",
                })
            ).toBeEnabled();
        }
    );


    test.each([
        "placed",
        "out_for_delivery",
        "delivered",
        "cancelled",
    ])(
        "does not allow delivery creation when the order is %s",
        async (orderStatus) => {

            renderManagement({
                orderStatus,
            });

            await screen.findByText(
                /no delivery has been arranged/i
            );

            expect(
                screen.queryByRole("button", {
                    name: "Create delivery",
                })
            ).not.toBeInTheDocument();
        }
    );


    test.each([
        "pending",
        "assigned",
        "out_for_delivery",
    ])(
        "does not create another delivery when one is %s",
        async (status) => {

            getOrderDeliveries.mockResolvedValue([
                makeDelivery({
                    status,
                }),
            ]);

            renderManagement();

            await screen.findByText(
                DELIVERY_ID
            );

            expect(
                screen.queryByRole("button", {
                    name: /create.*delivery/i,
                })
            ).not.toBeInTheDocument();
        }
    );
});


// ============================================================
// Successful Delivery Creation
// ============================================================

describe("Delivery creation operations", () => {

    test("creates a delivery for the associated order", async () => {

        const user = userEvent.setup();

        createDelivery.mockResolvedValue(
            makeDelivery()
        );

        renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Create delivery",
            })
        );

        expect(
            createDelivery
        ).toHaveBeenCalledWith(ORDER_ID);

        expect(
            await screen.findByText(
                "Delivery created successfully."
            )
        ).toBeInTheDocument();

        expect(
            screen.getByText(
                "Awaiting driver assignment"
            )
        ).toBeInTheDocument();
    });


    test("loads eligible drivers after delivery creation", async () => {

        const user = userEvent.setup();

        createDelivery.mockResolvedValue(
            makeDelivery()
        );

        renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Create delivery",
            })
        );

        await waitForDrivers();

        expect(
            getEligibleDrivers
        ).toHaveBeenCalledTimes(1);

        expect(
            screen.getByRole("option", {
                name: "Driver Two",
            })
        ).toBeInTheDocument();
    });


    test("does not change the parent order status during creation", async () => {

        const user = userEvent.setup();

        createDelivery.mockResolvedValue(
            makeDelivery()
        );

        const {
            onOrderStatusChange,
        } = renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Create delivery",
            })
        );

        await screen.findByText(
            "Delivery created successfully."
        );

        expect(
            onOrderStatusChange
        ).not.toHaveBeenCalled();
    });


    test("displays backend creation errors", async () => {

        const user = userEvent.setup();

        createDelivery.mockRejectedValue(
            new Error(
                "Order already has an active delivery"
            )
        );

        renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Create delivery",
            })
        );

        expect(
            await screen.findByRole("alert")
        ).toHaveTextContent(
            "Order already has an active delivery"
        );

        expect(
            screen.queryByText(
                "Delivery created successfully."
            )
        ).not.toBeInTheDocument();

        expect(
            screen.getByRole("button", {
                name: "Create delivery",
            })
        ).toBeEnabled();
    });
});


// ============================================================
// Driver Discovery
// ============================================================

describe("Eligible driver discovery", () => {

    test("retrieves drivers for a pending delivery", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        renderManagement();

        await waitForDrivers();

        expect(
            getEligibleDrivers
        ).toHaveBeenCalledTimes(1);

        expect(
            screen.getByRole("option", {
                name: "Driver Two",
            })
        ).toBeInTheDocument();
    });


    test("displays a message when no drivers are eligible", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        getEligibleDrivers.mockResolvedValue([]);

        renderManagement();

        expect(
            await screen.findByText(
                /no eligible drivers are currently available/i
            )
        ).toBeInTheDocument();

        expect(
            screen.getByRole("button", {
                name: "Assign driver",
            })
        ).toBeDisabled();

        expect(
            screen.getByRole("combobox", {
                name: "Select driver",
            })
        ).toBeDisabled();
    });


    test("disables assignment until a driver is selected", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        renderManagement();

        await waitForDrivers();

        expect(
            screen.getByRole("button", {
                name: "Assign driver",
            })
        ).toBeDisabled();
    });


    test("displays eligible driver retrieval errors", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        getEligibleDrivers.mockRejectedValue(
            new Error("Unable to contact server")
        );

        renderManagement();

        expect(
            await screen.findByRole("alert")
        ).toHaveTextContent(
            "Unable to retrieve drivers"
        );

        expect(
            screen.getByRole("button", {
                name: "Assign driver",
            })
        ).toBeDisabled();
    });


    test("recovers from driver retrieval errors", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        getEligibleDrivers
            .mockRejectedValueOnce(
                new Error("Network unavailable")
            )
            .mockResolvedValueOnce(DRIVERS);

        renderManagement();

        await screen.findByRole("alert");

        await user.click(
            screen.getByRole("button", {
                name: "Refresh drivers",
            })
        );

        await waitForDrivers();

        expect(
            screen.queryByRole("alert")
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Driver Assignment
// ============================================================

describe("Driver assignment operations", () => {

    test("assigns the selected driver", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        assignDriver.mockResolvedValue(
            makeAssignedDelivery()
        );

        renderManagement();

        await waitForDrivers();

        await user.selectOptions(
            screen.getByRole("combobox", {
                name: "Select driver",
            }),
            "driver-1"
        );

        await user.click(
            screen.getByRole("button", {
                name: "Assign driver",
            })
        );

        expect(
            assignDriver
        ).toHaveBeenCalledWith(
            DELIVERY_ID,
            "driver-1"
        );

        expect(
            await screen.findByText(
                "Driver assigned successfully."
            )
        ).toBeInTheDocument();

        expect(
            screen.getByText(
                "Driver assigned"
            )
        ).toBeInTheDocument();
    });


    test("displays the assigned driver's name", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        renderManagement();

        await waitForDrivers();

        await waitFor(() => {

            const label = screen.getByText(
                "Assigned driver",
                { exact: true }
            );

            expect(
                label.parentElement
            ).toHaveTextContent("Driver One");
        });
    });


    test("does not modify the order status during assignment", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        assignDriver.mockResolvedValue(
            makeAssignedDelivery()
        );

        const {
            onOrderStatusChange,
        } = renderManagement();

        await waitForDrivers();

        await user.selectOptions(
            screen.getByRole("combobox", {
                name: "Select driver",
            }),
            "driver-1"
        );

        await user.click(
            screen.getByRole("button", {
                name: "Assign driver",
            })
        );

        await screen.findByText(
            "Driver assigned successfully."
        );

        expect(
            onOrderStatusChange
        ).not.toHaveBeenCalled();
    });


    test("preserves the pending delivery when assignment fails", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        assignDriver.mockRejectedValue(
            new Error("Driver account is inactive")
        );

        renderManagement();

        await waitForDrivers();

        await user.selectOptions(
            screen.getByRole("combobox", {
                name: "Select driver",
            }),
            "driver-1"
        );

        await user.click(
            screen.getByRole("button", {
                name: "Assign driver",
            })
        );

        expect(
            await screen.findByRole("alert")
        ).toHaveTextContent(
            "Driver account is inactive"
        );

        expect(
            screen.getByText(
                "Awaiting driver assignment"
            )
        ).toBeInTheDocument();

        expect(
            screen.queryByRole("button", {
                name: "Dispatch delivery",
            })
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Driver Reassignment
// ============================================================

describe("Driver reassignment operations", () => {

    test("selects the currently assigned eligible driver", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        renderManagement();

        await waitForDrivers();

        await waitFor(() => {

            expect(
                screen.getByRole("combobox", {
                    name: "Select driver",
                })
            ).toHaveValue("driver-1");
        });
    });


    test("disables reassignment to the existing driver", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        renderManagement();

        await waitForDrivers();

        await waitFor(() => {

            expect(
                screen.getByRole("combobox", {
                    name: "Select driver",
                })
            ).toHaveValue("driver-1");
        });

        expect(
            screen.getByRole("button", {
                name: "Reassign driver",
            })
        ).toBeDisabled();
    });


    test("allows reassignment to another eligible driver", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        assignDriver.mockResolvedValue(
            makeAssignedDelivery({
                driver_id: "driver-2",
            })
        );

        renderManagement();

        await waitForDrivers();

        await user.selectOptions(
            screen.getByRole("combobox", {
                name: "Select driver",
            }),
            "driver-2"
        );

        await user.click(
            screen.getByRole("button", {
                name: "Reassign driver",
            })
        );

        expect(
            assignDriver
        ).toHaveBeenCalledWith(
            DELIVERY_ID,
            "driver-2"
        );

        expect(
            await screen.findByText(
                "Driver reassigned successfully."
            )
        ).toBeInTheDocument();

        const label = screen.getByText(
            "Assigned driver",
            { exact: true }
        );

        expect(
            label.parentElement
        ).toHaveTextContent("Driver Two");
    });


    test("preserves an existing ineligible driver association", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery({
                driver_id: "inactive-driver",
            }),
        ]);

        renderManagement();

        await waitForDrivers();

        expect(
            screen.getByText(
                "Driver ID: inactive-driver"
            )
        ).toBeInTheDocument();

        expect(
            screen.getByRole("combobox", {
                name: "Select driver",
            })
        ).toHaveValue("");
    });


    test.each([
        "out_for_delivery",
        "delivered",
        "cancelled",
    ])(
        "does not allow reassignment when the delivery is %s",
        async (status) => {

            getOrderDeliveries.mockResolvedValue([
                makeDelivery({
                    status,
                    driver_id: "driver-1",
                }),
            ]);

            renderManagement();

            await screen.findByText(
                DELIVERY_ID
            );

            expect(
                screen.queryByRole("combobox", {
                    name: "Select driver",
                })
            ).not.toBeInTheDocument();

            expect(
                screen.queryByRole("button", {
                    name: "Reassign driver",
                })
            ).not.toBeInTheDocument();
        }
    );
});


// ============================================================
// Dispatch Eligibility
// ============================================================

describe("Delivery dispatch controls", () => {

    test("offers dispatch for a ready order with an assigned driver", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        renderManagement({
            orderStatus: "ready",
        });

        await waitForDrivers();

        expect(
            screen.getByRole("button", {
                name: "Dispatch delivery",
            })
        ).toBeEnabled();
    });


    test.each([
        "confirmed",
        "preparing",
    ])(
        "does not offer dispatch when the order is %s",
        async (orderStatus) => {

            getOrderDeliveries.mockResolvedValue([
                makeAssignedDelivery(),
            ]);

            renderManagement({
                orderStatus,
            });

            await waitForDrivers();

            expect(
                screen.queryByRole("button", {
                    name: "Dispatch delivery",
                })
            ).not.toBeInTheDocument();

            expect(
                screen.getByText(
                    /order must be ready before/i
                )
            ).toBeInTheDocument();
        }
    );


    test("does not offer dispatch for a pending delivery", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        renderManagement();

        await waitForDrivers();

        expect(
            screen.queryByRole("button", {
                name: "Dispatch delivery",
            })
        ).not.toBeInTheDocument();
    });


    test("does not offer dispatch without a driver association", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery({
                driver_id: null,
            }),
        ]);

        renderManagement();

        await waitForDrivers();

        expect(
            screen.queryByRole("button", {
                name: "Dispatch delivery",
            })
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Delivery Dispatch
// ============================================================

describe("Delivery dispatch operations", () => {

    test("dispatches an eligible delivery", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        updateDeliveryStatus.mockResolvedValue(
            makeDispatchedDelivery()
        );

        renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Dispatch delivery",
            })
        );

        expect(
            updateDeliveryStatus
        ).toHaveBeenCalledWith(
            DELIVERY_ID,
            "out_for_delivery"
        );

        expect(
            await screen.findByText(
                "Delivery dispatched successfully."
            )
        ).toBeInTheDocument();

        expect(
            screen.getByText("Out for delivery")
        ).toBeInTheDocument();
    });


    test("synchronizes the parent order after dispatch", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        updateDeliveryStatus.mockResolvedValue(
            makeDispatchedDelivery()
        );

        const {
            onOrderStatusChange,
        } = renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Dispatch delivery",
            })
        );

        await waitFor(() => {

            expect(
                onOrderStatusChange
            ).toHaveBeenCalledWith(
                ORDER_ID,
                "out_for_delivery"
            );
        });

        expect(
            onOrderStatusChange
        ).toHaveBeenCalledTimes(1);
    });


    test("does not modify the parent order after failed dispatch", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        updateDeliveryStatus.mockRejectedValue(
            new Error(
                "Driver already has a delivery out for delivery"
            )
        );

        const {
            onOrderStatusChange,
        } = renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Dispatch delivery",
            })
        );

        expect(
            await screen.findByRole("alert")
        ).toHaveTextContent(
            "Driver already has a delivery out for delivery"
        );

        expect(
            screen.getByText("Driver assigned")
        ).toBeInTheDocument();

        expect(
            onOrderStatusChange
        ).not.toHaveBeenCalled();

        expect(
            screen.getByRole("button", {
                name: "Dispatch delivery",
            })
        ).toBeEnabled();
    });
});


// ============================================================
// Delivery Completion
// ============================================================

describe("Delivery completion operations", () => {

    test("completes a dispatched delivery", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDispatchedDelivery(),
        ]);

        updateDeliveryStatus.mockResolvedValue(
            makeCompletedDelivery()
        );

        renderManagement({
            orderStatus: "out_for_delivery",
        });

        await user.click(
            await screen.findByRole("button", {
                name: "Complete delivery",
            })
        );

        expect(
            updateDeliveryStatus
        ).toHaveBeenCalledWith(
            DELIVERY_ID,
            "delivered"
        );

        expect(
            await screen.findByText(
                "Delivery completed successfully."
            )
        ).toBeInTheDocument();

        expect(
            screen.getByText("Delivered")
        ).toBeInTheDocument();
    });


    test("synchronizes the parent order after completion", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDispatchedDelivery(),
        ]);

        updateDeliveryStatus.mockResolvedValue(
            makeCompletedDelivery()
        );

        const {
            onOrderStatusChange,
        } = renderManagement({
            orderStatus: "out_for_delivery",
        });

        await user.click(
            await screen.findByRole("button", {
                name: "Complete delivery",
            })
        );

        await waitFor(() => {

            expect(
                onOrderStatusChange
            ).toHaveBeenCalledWith(
                ORDER_ID,
                "delivered"
            );
        });
    });


    test("displays the delivery completion timestamp", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeCompletedDelivery(),
        ]);

        renderManagement({
            orderStatus: "delivered",
        });

        const label = await screen.findByText(
            "Delivered at"
        );

        expect(
            label.parentElement
        ).toHaveTextContent(
            expectedTimestamp(DELIVERED_AT)
        );
    });


    test("does not offer completion before dispatch", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        renderManagement();

        await waitForDrivers();

        expect(
            screen.queryByRole("button", {
                name: "Complete delivery",
            })
        ).not.toBeInTheDocument();
    });


    test("preserves the dispatched status when completion fails", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDispatchedDelivery(),
        ]);

        updateDeliveryStatus.mockRejectedValue(
            new Error("Unable to complete delivery")
        );

        const {
            onOrderStatusChange,
        } = renderManagement({
            orderStatus: "out_for_delivery",
        });

        await user.click(
            await screen.findByRole("button", {
                name: "Complete delivery",
            })
        );

        expect(
            await screen.findByRole("alert")
        ).toHaveTextContent(
            "Unable to complete delivery"
        );

        expect(
            screen.getByText("Out for delivery")
        ).toBeInTheDocument();

        expect(
            onOrderStatusChange
        ).not.toHaveBeenCalled();
    });
});


// ============================================================
// Delivery Cancellation Confirmation
// ============================================================

describe("Delivery cancellation confirmation", () => {

    test("requires explicit confirmation before cancellation", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Cancel delivery",
            })
        );

        expect(
            screen.getByRole("group", {
                name: "Confirm delivery cancellation",
            })
        ).toBeInTheDocument();

        expect(
            updateDeliveryStatus
        ).not.toHaveBeenCalled();
    });


    test("explains that delivery cancellation does not cancel the order", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Cancel delivery",
            })
        );

        expect(
            screen.getByText(
                /the associated order will not be cancelled/i
            )
        ).toBeInTheDocument();
    });


    test("allows staff to dismiss cancellation", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Cancel delivery",
            })
        );

        await user.click(
            screen.getByRole("button", {
                name: "Keep delivery",
            })
        );

        expect(
            screen.queryByRole("group", {
                name: "Confirm delivery cancellation",
            })
        ).not.toBeInTheDocument();

        expect(
            updateDeliveryStatus
        ).not.toHaveBeenCalled();

        expect(
            screen.getByRole("button", {
                name: "Cancel delivery",
            })
        ).toBeEnabled();
    });


    test("disables dispatch during cancellation confirmation", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Cancel delivery",
            })
        );

        expect(
            screen.getByRole("button", {
                name: "Dispatch delivery",
            })
        ).toBeDisabled();
    });
});


// ============================================================
// Delivery Cancellation Operations
// ============================================================

describe("Delivery cancellation operations", () => {

    test.each([
        "pending",
        "assigned",
    ])(
        "cancels a delivery with status %s",
        async (status) => {

            const user = userEvent.setup();

            const originalDelivery = makeDelivery({
                status,
                driver_id: status === "assigned"
                    ? "driver-1"
                    : null,
            });

            getOrderDeliveries.mockResolvedValue([
                originalDelivery,
            ]);

            updateDeliveryStatus.mockResolvedValue({
                ...originalDelivery,
                status: "cancelled",
            });

            renderManagement();

            await user.click(
                await screen.findByRole("button", {
                    name: "Cancel delivery",
                })
            );

            await user.click(
                screen.getByRole("button", {
                    name: "Confirm cancellation",
                })
            );

            expect(
                updateDeliveryStatus
            ).toHaveBeenCalledWith(
                DELIVERY_ID,
                "cancelled"
            );

            expect(
                await screen.findByText(
                    "Delivery cancelled successfully."
                )
            ).toBeInTheDocument();

            expect(
                screen.getByText("Cancelled")
            ).toBeInTheDocument();
        }
    );


    test("does not modify the associated order status", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        updateDeliveryStatus.mockResolvedValue(
            makeCancelledDelivery()
        );

        const {
            onOrderStatusChange,
        } = renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Cancel delivery",
            })
        );

        await user.click(
            screen.getByRole("button", {
                name: "Confirm cancellation",
            })
        );

        await screen.findByText(
            "Delivery cancelled successfully."
        );

        expect(
            onOrderStatusChange
        ).not.toHaveBeenCalled();
    });


    test.each([
        "out_for_delivery",
        "delivered",
        "cancelled",
    ])(
        "does not offer cancellation when a delivery is %s",
        async (status) => {

            getOrderDeliveries.mockResolvedValue([
                makeDelivery({
                    status,
                }),
            ]);

            renderManagement();

            await screen.findByText(
                DELIVERY_ID
            );

            expect(
                screen.queryByRole("button", {
                    name: "Cancel delivery",
                })
            ).not.toBeInTheDocument();
        }
    );


    test("preserves existing delivery information when cancellation fails", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        updateDeliveryStatus.mockRejectedValue(
            new Error("Cancellation rejected")
        );

        renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Cancel delivery",
            })
        );

        await user.click(
            screen.getByRole("button", {
                name: "Confirm cancellation",
            })
        );

        expect(
            await screen.findByRole("alert")
        ).toHaveTextContent(
            "Cancellation rejected"
        );

        expect(
            screen.getByText(
                "Awaiting driver assignment"
            )
        ).toBeInTheDocument();

        expect(
            screen.queryByText(
                "Delivery cancelled successfully."
            )
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Replacement Deliveries
// ============================================================

describe("Replacement delivery creation", () => {

    test("allows replacement of a cancelled delivery", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeCancelledDelivery(),
        ]);

        renderManagement({
            orderStatus: "ready",
        });

        expect(
            await screen.findByRole("button", {
                name: "Create replacement delivery",
            })
        ).toBeEnabled();
    });


    test("preserves the cancelled delivery when a replacement is created", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeCancelledDelivery({
                id: "delivery-old",
            }),
        ]);

        createDelivery.mockResolvedValue(
            makeDelivery({
                id: "delivery-new",
            })
        );

        renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Create replacement delivery",
            })
        );

        expect(
            await screen.findByText(
                "delivery-new"
            )
        ).toBeInTheDocument();

        await user.click(
            screen.getByText(
                "Previous deliveries (1)"
            )
        );

        expect(
            screen.getByText("delivery-old")
        ).toBeVisible();

        expect(
            screen.getByText("Cancelled")
        ).toBeVisible();
    });


    test("does not replace a delivery for a cancelled order", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeCancelledDelivery(),
        ]);

        renderManagement({
            orderStatus: "cancelled",
        });

        await screen.findByText("Cancelled");

        expect(
            screen.queryByRole("button", {
                name: "Create replacement delivery",
            })
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Historical Delivery Presentation
// ============================================================

describe("Delivery management history", () => {

    test("prioritizes the active delivery", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeCancelledDelivery({
                id: "delivery-old",
            }),
            makeAssignedDelivery({
                id: "delivery-active",
            }),
        ]);

        renderManagement();

        expect(
            await screen.findByText(
                "delivery-active"
            )
        ).toBeVisible();

        expect(
            screen.getByText(
                "Previous deliveries (1)"
            )
        ).toBeInTheDocument();
    });


    test("displays previous deliveries in an expandable section", async () => {

        const user = userEvent.setup();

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

        renderManagement();

        const summary = await screen.findByText(
            "Previous deliveries (2)"
        );

        await user.click(summary);

        expect(
            screen.getByText("delivery-old-1")
        ).toBeVisible();

        expect(
            screen.getByText("delivery-old-2")
        ).toBeVisible();
    });


    test("does not provide modification controls for historical deliveries", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery({
                id: "delivery-current",
            }),
            makeCancelledDelivery({
                id: "delivery-old",
            }),
        ]);

        renderManagement();

        const summary = await screen.findByText(
            "Previous deliveries (1)"
        );

        await user.click(summary);

        const history = within(
            summary.parentElement
        );

        expect(
            history.queryByRole("button")
        ).not.toBeInTheDocument();

        expect(
            history.queryByRole("combobox")
        ).not.toBeInTheDocument();
    });


    test("does not display an empty historical section", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        renderManagement();

        await screen.findByText(
            DELIVERY_ID
        );

        expect(
            screen.queryByText(
                /previous deliveries/i
            )
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Retrieval Errors and Recovery
// ============================================================

describe("Delivery management retrieval errors", () => {

    test("displays initial delivery retrieval errors", async () => {

        getOrderDeliveries.mockRejectedValue(
            new Error("Permission denied")
        );

        renderManagement();

        expect(
            await screen.findByRole("alert")
        ).toHaveTextContent(
            "Permission denied"
        );

        expect(
            screen.queryByRole("button", {
                name: "Create delivery",
            })
        ).not.toBeInTheDocument();
    });


    test("allows retrieval to be retried after failure", async () => {

        const user = userEvent.setup();

        getOrderDeliveries
            .mockRejectedValueOnce(
                new Error("Network unavailable")
            )
            .mockResolvedValueOnce([]);

        renderManagement();

        await screen.findByRole("alert");

        await user.click(
            screen.getByRole("button", {
                name: "Refresh delivery",
            })
        );

        expect(
            await screen.findByRole("button", {
                name: "Create delivery",
            })
        ).toBeEnabled();

        expect(
            screen.queryByRole("alert")
        ).not.toBeInTheDocument();
    });


    test("preserves previously retrieved records after refresh failure", async () => {

        const user = userEvent.setup();

        getOrderDeliveries
            .mockResolvedValueOnce([
                makeAssignedDelivery(),
            ])
            .mockRejectedValueOnce(
                new Error("Network unavailable")
            );

        renderManagement();

        await waitForDrivers();

        await user.click(
            screen.getByRole("button", {
                name: "Refresh delivery",
            })
        );

        expect(
            await screen.findByRole("alert")
        ).toHaveTextContent(
            "Network unavailable"
        );

        expect(
            screen.getByText("Driver assigned")
        ).toBeInTheDocument();

        expect(
            screen.getByRole("button", {
                name: "Dispatch delivery",
            })
        ).toBeDisabled();
    });


    test("restores management controls after successful retrieval", async () => {

        const user = userEvent.setup();

        getOrderDeliveries
            .mockResolvedValueOnce([
                makeAssignedDelivery(),
            ])
            .mockRejectedValueOnce(
                new Error("Network unavailable")
            )
            .mockResolvedValueOnce([
                makeAssignedDelivery(),
            ]);

        renderManagement();

        await waitForDrivers();

        await user.click(
            screen.getByRole("button", {
                name: "Refresh delivery",
            })
        );

        await screen.findByRole("alert");

        await user.click(
            screen.getByRole("button", {
                name: "Refresh delivery",
            })
        );

        await waitFor(() => {

            expect(
                screen.getByRole("button", {
                    name: "Dispatch delivery",
                })
            ).toBeEnabled();
        });

        expect(
            screen.queryByRole("alert")
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Manual Delivery Refresh
// ============================================================

describe("Manual delivery management refresh", () => {

    test("retrieves updated delivery records", async () => {

        const user = userEvent.setup();

        getOrderDeliveries
            .mockResolvedValueOnce([
                makeDelivery(),
            ])
            .mockResolvedValueOnce([
                makeAssignedDelivery(),
            ]);

        renderManagement();

        await waitForDrivers();

        await user.click(
            screen.getByRole("button", {
                name: "Refresh delivery",
            })
        );

        expect(
            await screen.findByText(
                "Driver assigned"
            )
        ).toBeInTheDocument();

        expect(
            getOrderDeliveries
        ).toHaveBeenCalledTimes(2);
    });


    test("refreshes eligible driver information", async () => {

        const user = userEvent.setup();

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        getEligibleDrivers
            .mockResolvedValueOnce(DRIVERS)
            .mockResolvedValueOnce([
                {
                    id: "driver-3",
                    name: "Driver Three",
                },
            ]);

        renderManagement();

        await waitForDrivers();

        await user.click(
            screen.getByRole("button", {
                name: "Refresh drivers",
            })
        );

        expect(
            await screen.findByRole("option", {
                name: "Driver Three",
            })
        ).toBeInTheDocument();

        expect(
            screen.queryByRole("option", {
                name: "Driver One",
            })
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Pending Persistent Operations
// ============================================================

describe("Pending delivery modification requests", () => {

    test("prevents repeated delivery creation submissions", async () => {

        const user = userEvent.setup();

        const request = deferredPromise();

        createDelivery.mockReturnValue(
            request.promise
        );

        renderManagement();

        const button = await screen.findByRole(
            "button",
            {
                name: "Create delivery",
            }
        );

        await user.click(button);

        expect(button).toBeDisabled();

        await user.click(button);

        expect(
            createDelivery
        ).toHaveBeenCalledTimes(1);

        await act(async () => {

            request.resolve(
                makeDelivery()
            );
        });

        expect(
            screen.getByText(
                "Delivery created successfully."
            )
        ).toBeInTheDocument();
    });


    test("does not apply dispatch before backend confirmation", async () => {

        const user = userEvent.setup();

        const request = deferredPromise();

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        updateDeliveryStatus.mockReturnValue(
            request.promise
        );

        const {
            onOrderStatusChange,
        } = renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Dispatch delivery",
            })
        );

        expect(
            screen.getByText("Driver assigned")
        ).toBeInTheDocument();

        expect(
            screen.queryByText("Out for delivery")
        ).not.toBeInTheDocument();

        expect(
            onOrderStatusChange
        ).not.toHaveBeenCalled();

        await act(async () => {

            request.resolve(
                makeDispatchedDelivery()
            );
        });

        expect(
            screen.getByText("Out for delivery")
        ).toBeInTheDocument();

        expect(
            onOrderStatusChange
        ).toHaveBeenCalledWith(
            ORDER_ID,
            "out_for_delivery"
        );
    });


    test("disables competing lifecycle controls during dispatch", async () => {

        const user = userEvent.setup();

        const request = deferredPromise();

        getOrderDeliveries.mockResolvedValue([
            makeAssignedDelivery(),
        ]);

        updateDeliveryStatus.mockReturnValue(
            request.promise
        );

        renderManagement();

        await waitForDrivers();

        await user.click(
            screen.getByRole("button", {
                name: "Dispatch delivery",
            })
        );

        expect(
            screen.getByRole("button", {
                name: "Dispatch delivery",
            })
        ).toBeDisabled();

        expect(
            screen.getByRole("button", {
                name: "Cancel delivery",
            })
        ).toBeDisabled();

        expect(
            screen.getByRole("button", {
                name: "Refresh delivery",
            })
        ).toBeDisabled();

        expect(
            screen.getByRole("combobox", {
                name: "Select driver",
            })
        ).toBeDisabled();

        await act(async () => {

            request.resolve(
                makeDispatchedDelivery()
            );
        });
    });


    test("marks the management region as busy during an operation", async () => {

        const user = userEvent.setup();

        const request = deferredPromise();

        createDelivery.mockReturnValue(
            request.promise
        );

        renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Create delivery",
            })
        );

        const region = screen.getByRole(
            "region",
            {
                name: "Delivery management",
            }
        );

        expect(region).toHaveAttribute(
            "aria-busy",
            "true"
        );

        await act(async () => {

            request.resolve(
                makeDelivery()
            );
        });

        expect(region).toHaveAttribute(
            "aria-busy",
            "false"
        );
    });
});


// ============================================================
// Order Changes and Outdated Responses
// ============================================================

describe("Delivery management order changes", () => {

    test("retrieves deliveries when the associated order changes", async () => {

        getOrderDeliveries
            .mockResolvedValueOnce([
                makeAssignedDelivery(),
            ])
            .mockResolvedValueOnce([]);

        const { rerender } = renderManagement();

        await waitForDrivers();

        rerender(
            <DeliveryManagement
                orderId="another-order"
                orderStatus="ready"
            />
        );

        await screen.findByRole("button", {
            name: "Create delivery",
        });

        expect(
            getOrderDeliveries
        ).toHaveBeenLastCalledWith(
            "another-order"
        );

        expect(
            screen.queryByText(DELIVERY_ID)
        ).not.toBeInTheDocument();
    });


    test("ignores an outdated retrieval response", async () => {

        const originalRequest = deferredPromise();

        getOrderDeliveries
            .mockReturnValueOnce(
                originalRequest.promise
            )
            .mockResolvedValueOnce([]);

        const { rerender } = renderManagement();

        rerender(
            <DeliveryManagement
                orderId="another-order"
                orderStatus="ready"
            />
        );

        await screen.findByRole("button", {
            name: "Create delivery",
        });

        await act(async () => {

            originalRequest.resolve([
                makeAssignedDelivery(),
            ]);
        });

        expect(
            screen.queryByText(DELIVERY_ID)
        ).not.toBeInTheDocument();

        expect(
            screen.getByRole("button", {
                name: "Create delivery",
            })
        ).toBeEnabled();
    });


    test("does not apply an obsolete operation to another order", async () => {

        const user = userEvent.setup();

        const request = deferredPromise();

        getOrderDeliveries
            .mockResolvedValueOnce([])
            .mockResolvedValueOnce([]);

        createDelivery.mockReturnValue(
            request.promise
        );

        const { rerender } = renderManagement();

        await user.click(
            await screen.findByRole("button", {
                name: "Create delivery",
            })
        );

        rerender(
            <DeliveryManagement
                orderId="another-order"
                orderStatus="ready"
            />
        );

        await waitFor(() => {

            expect(
                managementRegion().getByRole(
                    "button",
                    {
                        name: "Create delivery",
                    }
                )
            ).toBeEnabled();
        });

        await act(async () => {

            request.resolve(
                makeDelivery()
            );
        });

        expect(
            screen.queryByText(DELIVERY_ID)
        ).not.toBeInTheDocument();

        expect(
            screen.queryByText(
                "Delivery created successfully."
            )
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Terminal Delivery Presentation
// ============================================================

describe("Terminal delivery management", () => {

    test("does not offer modification controls for completed deliveries", async () => {

        getOrderDeliveries.mockResolvedValue([
            makeCompletedDelivery(),
        ]);

        renderManagement({
            orderStatus: "delivered",
        });

        await screen.findByText("Delivered");

        const buttons = managementRegion()
            .getAllByRole("button");

        expect(buttons).toHaveLength(1);

        expect(buttons[0]).toHaveTextContent(
            "Refresh delivery"
        );

        expect(
            screen.queryByRole("combobox")
        ).not.toBeInTheDocument();
    });
});
