
import {
    beforeEach,
    describe,
    expect,
    test,
    vi,
} from "vitest";

import {
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";

import userEvent from "@testing-library/user-event";

import {
    MemoryRouter,
    Route,
    Routes,
} from "react-router-dom";

import OwnerOrders from "../pages/OwnerOrders/OwnerOrders";

import {
    getRestaurantOrders,
    updateOrderStatus,
} from "../api/orders";

import {
    assignDriver,
    createDelivery,
    getEligibleDrivers,
    getOrderDeliveries,
    updateDeliveryStatus,
} from "../api/deliveries";

import {
    ALLOWED_NEXT_STATUSES,
    ORDER_STATUS_LABELS,
    STATUS_ACTION_LABELS,
    getNextStatuses,
} from "../utils/orderStatus";

// Mock the order API so no backend is required.
vi.mock("../api/orders", () => ({
    getRestaurantOrders: vi.fn(),
    updateOrderStatus: vi.fn(),
}));

// Mock the delivery API so staff order management
// can be tested without a running backend.
vi.mock("../api/deliveries", () => ({
    assignDriver: vi.fn(),
    createDelivery: vi.fn(),
    getEligibleDrivers: vi.fn(),
    getOrderDeliveries: vi.fn(),
    updateDeliveryStatus: vi.fn(),
}));


// ============================================================
// Delivery Integration Test Data
// ============================================================

/**
 * Construct a representative delivery associated with
 * the default restaurant order.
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


function makeOrder(overrides = {}) {
    return {
        id: "order-1",
        customer_id: "customer1",
        restaurant_id: 1,
        items: [
            {
                item_id: "item-1",
                name: "Margherita Pizza",
                description: "Tomato and mozzarella",
                quantity: 2,
                unit_price: 10,
                total_price: 20,
            },
        ],
        subtotal: 20,
        total: 20,
        status: "placed",
        ...overrides,
    };
}

function renderOwnerOrders() {
    return render(
        <MemoryRouter initialEntries={["/owner/restaurants/1/orders"]}>
            <Routes>
                <Route
                    path="/owner/restaurants/:id/orders"
                    element={<OwnerOrders />}
                />

                <Route
                    path="/owner/restaurants/:id"
                    element={<h1>Restaurant Page</h1>}
                />
            </Routes>
        </MemoryRouter>
    );
}

beforeEach(() => {

    vi.resetAllMocks();

    // Orders have no associated deliveries unless
    // a test explicitly configures delivery records.
    getOrderDeliveries.mockResolvedValue([]);

    // Provide representative eligible driver accounts.
    getEligibleDrivers.mockResolvedValue([
        {
            id: "driver-1",
            name: "Driver One",
        },
        {
            id: "driver-2",
            name: "Driver Two",
        },
    ]);
});

describe("Order status steps", () => {
    test("every status has an entry", () => {
        expect(Object.keys(ALLOWED_NEXT_STATUSES)).toEqual(
            Object.keys(ORDER_STATUS_LABELS)
        );
    });

    test("every next status is a real status with a button label", () => {
        for (const nexts of Object.values(ALLOWED_NEXT_STATUSES)) {
            for (const next of nexts) {
                expect(ORDER_STATUS_LABELS[next]).toBeDefined();
                expect(STATUS_ACTION_LABELS[next]).toBeDefined();
            }
        }
    });

    test("matches the backend's allowed steps", () => {
        expect(getNextStatuses("placed")).toEqual([
            "confirmed",
            "cancelled",
        ]);
        expect(getNextStatuses("confirmed")).toEqual([
            "preparing",
            "cancelled",
        ]);
        expect(getNextStatuses("preparing")).toEqual(["ready"]);
        expect(getNextStatuses("ready")).toEqual([
            "out_for_delivery",
        ]);
        expect(getNextStatuses("out_for_delivery")).toEqual([
            "delivered",
        ]);
    });

    test("final and unknown statuses have no next steps", () => {
        expect(getNextStatuses("delivered")).toEqual([]);
        expect(getNextStatuses("cancelled")).toEqual([]);
        expect(getNextStatuses("banana")).toEqual([]);
    });

    test("a missing status is treated as placed", () => {
        expect(getNextStatuses(undefined)).toEqual([
            "confirmed",
            "cancelled",
        ]);
    });
});

describe("Owner order management page", () => {
    test("shows a loading message", () => {
        getRestaurantOrders.mockReturnValue(new Promise(() => {}));

        renderOwnerOrders();

        expect(
            screen.getByText("Loading orders...")
        ).toBeInTheDocument();
    });

    test("loads the orders for the restaurant in the URL", async () => {
        getRestaurantOrders.mockResolvedValue([makeOrder()]);

        renderOwnerOrders();

        await screen.findByText("order-1");

        expect(getRestaurantOrders).toHaveBeenCalledWith("1");
    });

    test("shows each order with its items, total and status", async () => {
        getRestaurantOrders.mockResolvedValue([
            makeOrder({ id: "order-1", status: "preparing" }),
            makeOrder({ id: "order-2", status: "ready", total: 33.5 }),
        ]);

        renderOwnerOrders();

        expect(await screen.findByText("order-1")).toBeInTheDocument();
        expect(screen.getByText("order-2")).toBeInTheDocument();
        expect(screen.getByText("Preparing")).toBeInTheDocument();
        expect(screen.getByText("Ready")).toBeInTheDocument();
        expect(screen.getByText("$33.50")).toBeInTheDocument();
        expect(
            screen.getAllByText("2 × Margherita Pizza")
        ).toHaveLength(2);
    });

    test("shows an empty message when there are no orders", async () => {
        getRestaurantOrders.mockResolvedValue([]);

        renderOwnerOrders();

        expect(
            await screen.findByText("No orders yet")
        ).toBeInTheDocument();
    });

    test("shows an error if the orders cannot be loaded", async () => {
        getRestaurantOrders.mockRejectedValue(
            new Error("You do not have permission to view these orders.")
        );

        renderOwnerOrders();

        expect(await screen.findByRole("alert")).toHaveTextContent(
            "You do not have permission to view these orders."
        );
    });

    test("a placed order offers Confirm and Cancel only", async () => {
        getRestaurantOrders.mockResolvedValue([makeOrder()]);

        renderOwnerOrders();

        await screen.findByText("order-1");

        expect(
            screen.getByRole("button", { name: "Confirm order" })
        ).toBeInTheDocument();
        expect(
            screen.getByRole("button", { name: "Cancel order" })
        ).toBeInTheDocument();
        expect(
            screen.queryByRole("button", { name: "Mark ready" })
        ).not.toBeInTheDocument();
    });

    test("a preparing order cannot be cancelled", async () => {
        getRestaurantOrders.mockResolvedValue([
            makeOrder({ status: "preparing" }),
        ]);

        renderOwnerOrders();

        await screen.findByText("order-1");

        expect(
            screen.getByRole("button", { name: "Mark ready" })
        ).toBeInTheDocument();
        expect(
            screen.queryByRole("button", { name: "Cancel order" })
        ).not.toBeInTheDocument();
    });

    test.each(["delivered", "cancelled"])(
        "a %s order has no further order progression controls",
        async (status) => {
            getRestaurantOrders.mockResolvedValue([
                makeOrder({ status }),
            ]);

            renderOwnerOrders();

            await screen.findByText("order-1");

            expect(screen.queryByRole("button", {
                name: /confirm|start|mark|out for|cancel order/i,
            })).not.toBeInTheDocument();
            expect(
                screen.getByText(
    "No further order status updates are available."
)
            ).toBeInTheDocument();
        }
    );

    test("clicking a step updates the order and its buttons", async () => {
        const user = userEvent.setup();

        getRestaurantOrders.mockResolvedValue([makeOrder()]);
        updateOrderStatus.mockResolvedValue({
            id: "order-1",
            status: "confirmed",
        });

        renderOwnerOrders();

        await user.click(
            await screen.findByRole("button", {
                name: "Confirm order",
            })
        );

        expect(updateOrderStatus).toHaveBeenCalledWith(
            "order-1",
            "confirmed"
        );

        expect(
            await screen.findByText("Confirmed")
        ).toBeInTheDocument();

        // The next steps for a confirmed order are now offered.
        expect(
            screen.getByRole("button", { name: "Start preparing" })
        ).toBeInTheDocument();
        expect(
            screen.queryByRole("button", { name: "Confirm order" })
        ).not.toBeInTheDocument();
    });

    test("only the clicked order changes", async () => {
        const user = userEvent.setup();

        getRestaurantOrders.mockResolvedValue([
            makeOrder({ id: "order-1" }),
            makeOrder({ id: "order-2" }),
        ]);
        updateOrderStatus.mockResolvedValue({
            id: "order-1",
            status: "confirmed",
        });

        renderOwnerOrders();

        const [firstConfirm] = await screen.findAllByRole("button", {
            name: "Confirm order",
        });

        await user.click(firstConfirm);

        await screen.findByText("Confirmed");

        // The second order is still placed and can still be confirmed.
        expect(screen.getByText("Placed")).toBeInTheDocument();
        expect(
            screen.getAllByRole("button", { name: "Confirm order" })
        ).toHaveLength(1);
    });

    test("shows the error and keeps the status if the update fails", async () => {
        const user = userEvent.setup();

        getRestaurantOrders.mockResolvedValue([makeOrder()]);
        updateOrderStatus.mockRejectedValue(
            new Error("Cannot change an order from placed to delivered")
        );

        renderOwnerOrders();

        await user.click(
            await screen.findByRole("button", {
                name: "Confirm order",
            })
        );

        expect(await screen.findByRole("alert")).toHaveTextContent(
            "Cannot change an order from placed to delivered"
        );

        expect(screen.getByText("Placed")).toBeInTheDocument();
        expect(
            screen.getByRole("button", { name: "Confirm order" })
        ).toBeEnabled();
    });

    test("disables an order's buttons while it is updating", async () => {
        const user = userEvent.setup();

        let finish;

        getRestaurantOrders.mockResolvedValue([makeOrder()]);
        updateOrderStatus.mockReturnValue(
            new Promise((resolve) => {
                finish = resolve;
            })
        );

        renderOwnerOrders();

        await user.click(
            await screen.findByRole("button", {
                name: "Confirm order",
            })
        );

        expect(
            screen.getByRole("button", { name: "Confirm order" })
        ).toBeDisabled();
        expect(
            screen.getByRole("button", { name: "Cancel order" })
        ).toBeDisabled();

        finish({ id: "order-1", status: "confirmed" });

        await screen.findByText("Confirmed");
    });

    test("refresh reloads the orders", async () => {
        const user = userEvent.setup();

        getRestaurantOrders
            .mockResolvedValueOnce([makeOrder()])
            .mockResolvedValueOnce([
                makeOrder(),
                makeOrder({ id: "order-9" }),
            ]);

        renderOwnerOrders();

        await screen.findByText("order-1");

        await user.click(
            screen.getByRole("button", { name: "Refresh orders" })
        );

        expect(await screen.findByText("order-9")).toBeInTheDocument();
        expect(getRestaurantOrders).toHaveBeenCalledTimes(2);
    });

    test("links back to the restaurant", async () => {
        const user = userEvent.setup();

        getRestaurantOrders.mockResolvedValue([]);

        renderOwnerOrders();

        await user.click(
            await screen.findByText("← Back to Restaurant")
        );

        expect(
            await screen.findByText("Restaurant Page")
        ).toBeInTheDocument();
    });
});


// ============================================================
// Staff Delivery Management Integration
// ============================================================

describe("Restaurant order delivery integration", () => {

    test("retrieves deliveries for each displayed order", async () => {

        getRestaurantOrders.mockResolvedValue([
            makeOrder({
                id: "order-1",
                status: "ready",
            }),
            makeOrder({
                id: "order-2",
                status: "preparing",
            }),
        ]);

        renderOwnerOrders();

        await screen.findAllByRole("region", {
            name: "Delivery management",
        });

        await waitFor(() => {

            expect(
                getOrderDeliveries
            ).toHaveBeenCalledWith("order-1");

            expect(
                getOrderDeliveries
            ).toHaveBeenCalledWith("order-2");
        });
    });


    test("offers delivery creation after order confirmation", async () => {

        const user = userEvent.setup();

        getRestaurantOrders.mockResolvedValue([
            makeOrder({
                status: "placed",
            }),
        ]);

        updateOrderStatus.mockResolvedValue({
            id: "order-1",
            status: "confirmed",
        });

        renderOwnerOrders();

        await screen.findByText(
            /no delivery has been arranged/i
        );

        expect(
            screen.queryByRole("button", {
                name: "Create delivery",
            })
        ).not.toBeInTheDocument();

        await user.click(
            screen.getByRole("button", {
                name: "Confirm order",
            })
        );

        expect(
            await screen.findByRole("button", {
                name: "Create delivery",
            })
        ).toBeEnabled();
    });


    test("creates and assigns a delivery from an order card", async () => {

        const user = userEvent.setup();

        getRestaurantOrders.mockResolvedValue([
            makeOrder({
                status: "ready",
            }),
        ]);

        createDelivery.mockResolvedValue(
            makeDelivery()
        );

        assignDriver.mockResolvedValue(
            makeDelivery({
                driver_id: "driver-1",
                status: "assigned",
            })
        );

        renderOwnerOrders();

        await user.click(
            await screen.findByRole("button", {
                name: "Create delivery",
            })
        );

        expect(
            createDelivery
        ).toHaveBeenCalledWith("order-1");

        await screen.findByRole("option", {
            name: "Driver One",
        });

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
            "delivery-1",
            "driver-1"
        );

        expect(
            await screen.findByText(
                "Driver assigned successfully."
            )
        ).toBeInTheDocument();

        // Assignment must not modify the associated
        // order's kitchen or delivery status.
        expect(
            screen.getByText("Ready")
        ).toHaveClass("order-status-ready");

        expect(
            updateOrderStatus
        ).not.toHaveBeenCalled();
    });


    test("does not allow direct order dispatch", async () => {

        getRestaurantOrders.mockResolvedValue([
            makeOrder({
                status: "ready",
            }),
        ]);

        renderOwnerOrders();

        await screen.findByRole("button", {
            name: "Create delivery",
        });

        expect(
            screen.queryByRole("button", {
                name: "Out for delivery",
            })
        ).not.toBeInTheDocument();

        expect(
            screen.queryByRole("button", {
                name: "Dispatch delivery",
            })
        ).not.toBeInTheDocument();
    });


    test("updates both statuses following successful dispatch", async () => {

        const user = userEvent.setup();

        getRestaurantOrders.mockResolvedValue([
            makeOrder({
                status: "ready",
            }),
        ]);

        getOrderDeliveries.mockResolvedValue([
            makeDelivery({
                driver_id: "driver-1",
                status: "assigned",
            }),
        ]);

        updateDeliveryStatus.mockResolvedValue(
            makeDelivery({
                driver_id: "driver-1",
                status: "out_for_delivery",
            })
        );

        const { container } = renderOwnerOrders();

        await user.click(
            await screen.findByRole("button", {
                name: "Dispatch delivery",
            })
        );

        expect(
            updateDeliveryStatus
        ).toHaveBeenCalledWith(
            "delivery-1",
            "out_for_delivery"
        );

        await waitFor(() => {

            expect(
                container.querySelector(
                    ".order-status-badge"
                )
            ).toHaveTextContent("Out for delivery");

            expect(
                container.querySelector(
                    ".delivery-status-badge"
                )
            ).toHaveTextContent("Out for delivery");
        });

        // The delivery endpoint coordinates persistence.
        // A separate order update must not be submitted.
        expect(
            updateOrderStatus
        ).not.toHaveBeenCalled();

        expect(
            screen.getByRole("button", {
                name: "Complete delivery",
            })
        ).toBeEnabled();
    });


    test("updates both statuses following successful completion", async () => {

        const user = userEvent.setup();

        getRestaurantOrders.mockResolvedValue([
            makeOrder({
                status: "out_for_delivery",
            }),
        ]);

        getOrderDeliveries.mockResolvedValue([
            makeDelivery({
                driver_id: "driver-1",
                status: "out_for_delivery",
            }),
        ]);

        updateDeliveryStatus.mockResolvedValue(
            makeDelivery({
                driver_id: "driver-1",
                status: "delivered",
                delivered_at: "2026-12-04T19:00:00Z",
            })
        );

        const { container } = renderOwnerOrders();

        await user.click(
            await screen.findByRole("button", {
                name: "Complete delivery",
            })
        );

        expect(
            updateDeliveryStatus
        ).toHaveBeenCalledWith(
            "delivery-1",
            "delivered"
        );

        await waitFor(() => {

            expect(
                container.querySelector(
                    ".order-status-badge"
                )
            ).toHaveTextContent("Delivered");

            expect(
                container.querySelector(
                    ".delivery-status-badge"
                )
            ).toHaveTextContent("Delivered");
        });

        expect(
            updateOrderStatus
        ).not.toHaveBeenCalled();

        expect(
            screen.queryByRole("button", {
                name: "Complete delivery",
            })
        ).not.toBeInTheDocument();
    });


    test("does not change the order status when dispatch fails", async () => {

        const user = userEvent.setup();

        getRestaurantOrders.mockResolvedValue([
            makeOrder({
                status: "ready",
            }),
        ]);

        getOrderDeliveries.mockResolvedValue([
            makeDelivery({
                driver_id: "driver-1",
                status: "assigned",
            }),
        ]);

        updateDeliveryStatus.mockRejectedValue(
            new Error(
                "Driver already has a delivery out for delivery"
            )
        );

        const { container } = renderOwnerOrders();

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
            container.querySelector(
                ".order-status-badge"
            )
        ).toHaveTextContent("Ready");

        expect(
            container.querySelector(
                ".delivery-status-badge"
            )
        ).toHaveTextContent("Driver assigned");

        expect(
            updateOrderStatus
        ).not.toHaveBeenCalled();
    });


    test("delivery progression changes only the associated order", async () => {

        const user = userEvent.setup();

        getRestaurantOrders.mockResolvedValue([
            makeOrder({
                id: "order-1",
                status: "ready",
            }),
            makeOrder({
                id: "order-2",
                status: "ready",
            }),
        ]);

        getOrderDeliveries.mockImplementation(
            async (orderId) => [
                makeDelivery({
                    id: `delivery-${orderId}`,
                    order_id: orderId,
                    driver_id: "driver-1",
                    status: "assigned",
                }),
            ]
        );

        updateDeliveryStatus.mockResolvedValue(
            makeDelivery({
                id: "delivery-order-1",
                order_id: "order-1",
                driver_id: "driver-1",
                status: "out_for_delivery",
            })
        );

        renderOwnerOrders();

        await screen.findByText("order-2");

        const firstCard = screen.getByText(
            "order-1",
            { exact: true }
        ).closest("article");

        const secondCard = screen.getByText(
            "order-2",
            { exact: true }
        ).closest("article");

        await user.click(
            await within(firstCard).findByRole(
                "button",
                {
                    name: "Dispatch delivery",
                }
            )
        );

        await waitFor(() => {

            expect(
                firstCard.querySelector(
                    ".order-status-badge"
                )
            ).toHaveTextContent("Out for delivery");
        });

        expect(
            secondCard.querySelector(
                ".order-status-badge"
            )
        ).toHaveTextContent("Ready");

        expect(
            updateDeliveryStatus
        ).toHaveBeenCalledWith(
            "delivery-order-1",
            "out_for_delivery"
        );
    });


    test("refreshing restaurant orders also refreshes deliveries", async () => {

        const user = userEvent.setup();

        getRestaurantOrders
            .mockResolvedValueOnce([
                makeOrder({
                    status: "ready",
                }),
            ])
            .mockResolvedValueOnce([
                makeOrder({
                    status: "out_for_delivery",
                }),
            ]);

        getOrderDeliveries
            .mockResolvedValueOnce([
                makeDelivery({
                    driver_id: "driver-1",
                    status: "assigned",
                }),
            ])
            .mockResolvedValueOnce([
                makeDelivery({
                    driver_id: "driver-1",
                    status: "out_for_delivery",
                }),
            ]);

        const { container } = renderOwnerOrders();

        await screen.findByText("Driver assigned");

        await user.click(
            screen.getByRole("button", {
                name: "Refresh orders",
            })
        );

        await waitFor(() => {

            expect(
                container.querySelector(
                    ".order-status-badge"
                )
            ).toHaveTextContent("Out for delivery");

            expect(
                container.querySelector(
                    ".delivery-status-badge"
                )
            ).toHaveTextContent("Out for delivery");
        });

        expect(
            getRestaurantOrders
        ).toHaveBeenCalledTimes(2);

        expect(
            getOrderDeliveries
        ).toHaveBeenCalledTimes(2);
    });
});
