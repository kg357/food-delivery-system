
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

import OrderHistory from "../pages/OrderHistory/OrderHistory";
import OrderConfirmation from "../pages/OrderConfirmation/OrderConfirmation";
import OrderStatusBadge from "../components/OrderStatusBadge/OrderStatusBadge";

import {
    ORDER_STATUS_LABELS,
    formatOrderStatus,
} from "../utils/orderStatus";

import {
    getOrder,
    getOrderHistory,
    getOrderStatus,
} from "../api/orders";

import { getOrderDeliveries } from "../api/deliveries";

// Mock the order API so no backend is required.
vi.mock("../api/orders", () => ({
    getOrder: vi.fn(),
    getOrderHistory: vi.fn(),
    getOrderStatus: vi.fn(),
    checkout: vi.fn(),
}));

// Mock the delivery API so order status tests remain
// independent of delivery retrieval and authentication.
vi.mock("../api/deliveries", () => ({
    getOrderDeliveries: vi.fn(),
}));

function makeOrder(overrides = {}) {
    return {
        id: "order-123",
        customer_id: "customer1",
        restaurant_id: 7,
        items: [
            {
                item_id: "item-1",
                name: "Margherita Pizza",
                description: "Tomato and mozzarella",
                quantity: 1,
                unit_price: 16.99,
                total_price: 16.99,
            },
        ],
        subtotal: 16.99,
        total: 16.99,
        status: "placed",
        ...overrides,
    };
}

function renderOrderDetails() {
    return render(
        <MemoryRouter initialEntries={["/orders/order-123"]}>
            <Routes>
                <Route
                    path="/orders/:orderId"
                    element={<OrderConfirmation />}
                />
            </Routes>
        </MemoryRouter>
    );
}

function renderOrderHistory() {
    return render(
        <MemoryRouter initialEntries={["/orders"]}>
            <Routes>
                <Route
                    path="/orders"
                    element={<OrderHistory />}
                />
            </Routes>
        </MemoryRouter>
    );
}

beforeEach(() => {
    vi.resetAllMocks();

    // Orders have no associated deliveries by default
    // unless a test explicitly specifies otherwise.
    getOrderDeliveries.mockResolvedValue([]);
});

describe("Order status labels", () => {
    test.each(Object.entries(ORDER_STATUS_LABELS))(
        "formats %s as %s",
        (status, label) => {
            expect(formatOrderStatus(status)).toBe(label);
        }
    );

    test("supports every status the backend defines", () => {
        expect(Object.keys(ORDER_STATUS_LABELS)).toEqual([
            "placed",
            "confirmed",
            "preparing",
            "ready",
            "out_for_delivery",
            "delivered",
            "cancelled",
        ]);
    });

    test("treats a missing status as placed", () => {
        expect(formatOrderStatus(undefined)).toBe("Placed");
        expect(formatOrderStatus(null)).toBe("Placed");
        expect(formatOrderStatus("")).toBe("Placed");
    });

    test("still displays an unexpected status", () => {
        expect(formatOrderStatus("waiting_for_pickup")).toBe(
            "Waiting for pickup"
        );
    });
});

describe("Order status badge", () => {
    test("shows the readable label", () => {
        render(<OrderStatusBadge status="out_for_delivery" />);

        expect(
            screen.getByText("Out for delivery")
        ).toBeInTheDocument();
    });

    test("uses a style specific to the status", () => {
        render(<OrderStatusBadge status="cancelled" />);

        expect(screen.getByText("Cancelled")).toHaveClass(
            "order-status-badge",
            "order-status-cancelled"
        );
    });

    test("shows Placed when no status is provided", () => {
        render(<OrderStatusBadge />);

        expect(screen.getByText("Placed")).toBeInTheDocument();
    });
});

describe("Order history status", () => {
    test("shows each order's status", async () => {
        getOrderHistory.mockResolvedValue([
            makeOrder({ id: "order-1", status: "preparing" }),
            makeOrder({ id: "order-2", status: "delivered" }),
        ]);

        renderOrderHistory();

        expect(
            await screen.findByText("Preparing")
        ).toBeInTheDocument();

        expect(screen.getByText("Delivered")).toBeInTheDocument();
    });

    test("shows Placed for an order without a status", async () => {
        const order = makeOrder({ id: "order-old" });
        delete order.status;

        getOrderHistory.mockResolvedValue([order]);

        renderOrderHistory();

        expect(
            await screen.findByText("Placed")
        ).toBeInTheDocument();
    });
});

describe("Order details status", () => {
    test("requests the status of the displayed order", async () => {
        getOrder.mockResolvedValue(makeOrder());
        getOrderStatus.mockResolvedValue({
            id: "order-123",
            status: "placed",
        });

        renderOrderDetails();

        await screen.findByText("Order ID: order-123");

        expect(getOrderStatus).toHaveBeenCalledWith("order-123");
    });

    test("shows the latest status from the status endpoint", async () => {
        getOrder.mockResolvedValue(
            makeOrder({ status: "placed" })
        );
        getOrderStatus.mockResolvedValue({
            id: "order-123",
            status: "preparing",
        });

        renderOrderDetails();

        expect(
            await screen.findByText("Preparing")
        ).toBeInTheDocument();
    });

    test("refreshes the status when the button is clicked", async () => {
        const user = userEvent.setup();

        getOrder.mockResolvedValue(makeOrder());
        getOrderStatus
            .mockResolvedValueOnce({
                id: "order-123",
                status: "placed",
            })
            .mockResolvedValueOnce({
                id: "order-123",
                status: "out_for_delivery",
            });

        renderOrderDetails();

        await screen.findByText("Placed");

        await user.click(
            screen.getByRole("button", {
                name: "Refresh status",
            })
        );

        expect(
            await screen.findByText("Out for delivery")
        ).toBeInTheDocument();

        expect(getOrderStatus).toHaveBeenCalledTimes(2);
    });

    test("disables the refresh button while refreshing", async () => {
        const user = userEvent.setup();

        let finishRefresh;

        getOrder.mockResolvedValue(makeOrder());
        getOrderStatus
            .mockResolvedValueOnce({
                id: "order-123",
                status: "placed",
            })
            .mockReturnValueOnce(
                new Promise((resolve) => {
                    finishRefresh = resolve;
                })
            );

        renderOrderDetails();

        await screen.findByText("Placed");

        await user.click(
            screen.getByRole("button", {
                name: "Refresh status",
            })
        );

        expect(
            screen.getByRole("button", { name: "Refreshing..." })
        ).toBeDisabled();

        finishRefresh({ id: "order-123", status: "confirmed" });

        expect(
            await screen.findByText("Confirmed")
        ).toBeInTheDocument();
    });

    test("shows an error if the status cannot be loaded", async () => {
        getOrder.mockResolvedValue(
            makeOrder({ status: "confirmed" })
        );
        getOrderStatus.mockRejectedValue(
            new Error("You do not have permission to access this order.")
        );

        renderOrderDetails();

        const alert = await screen.findByRole("alert");

        expect(alert).toHaveTextContent(
            "Unable to load the latest status"
        );
        expect(alert).toHaveTextContent(
            "You do not have permission to access this order."
        );

        // The order itself and its saved status remain visible.
        expect(screen.getByText("Confirmed")).toBeInTheDocument();
        expect(
            screen.getByText("Order ID: order-123")
        ).toBeInTheDocument();
    });

    test("clears the error after a successful refresh", async () => {
        const user = userEvent.setup();

        getOrder.mockResolvedValue(makeOrder());
        getOrderStatus
            .mockRejectedValueOnce(new Error("Network error"))
            .mockResolvedValueOnce({
                id: "order-123",
                status: "ready",
            });

        renderOrderDetails();

        await screen.findByRole("alert");

        await user.click(
            screen.getByRole("button", {
                name: "Refresh status",
            })
        );

        await waitFor(() => {
            expect(
                screen.queryByRole("alert")
            ).not.toBeInTheDocument();
        });

        expect(screen.getByText("Ready")).toBeInTheDocument();
    });
});


// ============================================================
// Customer Delivery Tracking Integration
// ============================================================

/**
 * Construct a delivery associated with the default
 * customer order used throughout this test module.
 */
function makeDelivery(overrides = {}) {

    return {
        id: "delivery-1",
        order_id: "order-123",
        driver_id: "driver-1",
        status: "assigned",
        created_at: "2026-12-04T18:00:00Z",
        updated_at: "2026-12-04T18:30:00Z",
        delivered_at: null,
        ...overrides,
    };
}


describe("Customer order delivery integration", () => {

    test("displays tracking on the individual order page", async () => {

        getOrder.mockResolvedValue(makeOrder());

        getOrderStatus.mockResolvedValue({
            id: "order-123",
            status: "confirmed",
        });

        renderOrderDetails();

        expect(
            await screen.findByRole("region", {
                name: "Delivery tracking",
            })
        ).toBeInTheDocument();

        await screen.findByText(
            "No delivery arranged yet"
        );

        expect(
            getOrderDeliveries
        ).toHaveBeenCalledWith("order-123");
    });


    test("displays the associated delivery status alongside order information", async () => {

        getOrder.mockResolvedValue(
            makeOrder({
                status: "ready",
            })
        );

        getOrderStatus.mockResolvedValue({
            id: "order-123",
            status: "ready",
        });

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        renderOrderDetails();

        expect(
            await screen.findByText("Ready")
        ).toHaveClass("order-status-ready");

        const tracking = await screen.findByRole(
            "region",
            {
                name: "Delivery tracking",
            }
        );

        expect(
            await within(tracking).findByText(
                "Driver assigned"
            )
        ).toBeInTheDocument();
    });


    test("refreshing delivery tracking also refreshes the order status", async () => {

        const user = userEvent.setup();

        getOrder.mockResolvedValue(
            makeOrder({
                status: "ready",
            })
        );

        getOrderStatus
            .mockResolvedValueOnce({
                id: "order-123",
                status: "ready",
            })
            .mockResolvedValueOnce({
                id: "order-123",
                status: "out_for_delivery",
            });

        getOrderDeliveries
            .mockResolvedValueOnce([
                makeDelivery(),
            ])
            .mockResolvedValueOnce([
                makeDelivery({
                    status: "out_for_delivery",
                }),
            ]);

        const {
            container,
        } = renderOrderDetails();

        await screen.findByText("Driver assigned");

        await user.click(
            screen.getByRole("button", {
                name: "Refresh tracking",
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
            getOrderDeliveries
        ).toHaveBeenCalledTimes(2);

        expect(
            getOrderStatus
        ).toHaveBeenCalledTimes(2);
    });


    test("displays completed delivery information after refresh", async () => {

        const user = userEvent.setup();

        getOrder.mockResolvedValue(
            makeOrder({
                status: "out_for_delivery",
            })
        );

        getOrderStatus
            .mockResolvedValueOnce({
                id: "order-123",
                status: "out_for_delivery",
            })
            .mockResolvedValueOnce({
                id: "order-123",
                status: "delivered",
            });

        getOrderDeliveries
            .mockResolvedValueOnce([
                makeDelivery({
                    status: "out_for_delivery",
                }),
            ])
            .mockResolvedValueOnce([
                makeDelivery({
                    status: "delivered",
                    delivered_at: "2026-12-04T19:00:00Z",
                }),
            ]);

        const {
            container,
        } = renderOrderDetails();

        await screen.findByText(
            "Your order is on its way."
        );

        await user.click(
            screen.getByRole("button", {
                name: "Refresh tracking",
            })
        );

        expect(
            await screen.findByText("Delivered at")
        ).toBeInTheDocument();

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
    });


    test("preserves order details when delivery retrieval fails", async () => {

        getOrder.mockResolvedValue(
            makeOrder({
                status: "ready",
            })
        );

        getOrderStatus.mockResolvedValue({
            id: "order-123",
            status: "ready",
        });

        getOrderDeliveries.mockRejectedValue(
            new Error("Delivery retrieval failed")
        );

        renderOrderDetails();

        const tracking = await screen.findByRole(
            "region",
            {
                name: "Delivery tracking",
            }
        );

        expect(
            await within(tracking).findByRole("alert")
        ).toHaveTextContent(
            "Delivery retrieval failed"
        );

        expect(
            screen.getByText("Order ID: order-123")
        ).toBeInTheDocument();

        expect(
            screen.getByText("Margherita Pizza")
        ).toBeInTheDocument();

        expect(
            screen.getByText("Ready")
        ).toBeInTheDocument();
    });


    test("does not retrieve deliveries when order retrieval fails", async () => {

        getOrder.mockRejectedValue(
            new Error("Order not found")
        );

        getOrderStatus.mockRejectedValue(
            new Error("Order not found")
        );

        renderOrderDetails();

        expect(
            await screen.findByRole("alert")
        ).toHaveTextContent("Order not found");

        expect(
            screen.queryByRole("region", {
                name: "Delivery tracking",
            })
        ).not.toBeInTheDocument();

        expect(
            getOrderDeliveries
        ).not.toHaveBeenCalled();
    });


    test("does not expose delivery management controls to customers", async () => {

        getOrder.mockResolvedValue(
            makeOrder({
                status: "ready",
            })
        );

        getOrderStatus.mockResolvedValue({
            id: "order-123",
            status: "ready",
        });

        getOrderDeliveries.mockResolvedValue([
            makeDelivery(),
        ]);

        renderOrderDetails();

        await screen.findByText("Driver assigned");

        expect(
            screen.queryByRole("region", {
                name: "Delivery management",
            })
        ).not.toBeInTheDocument();

        expect(
            screen.queryByRole("button", {
                name: "Assign driver",
            })
        ).not.toBeInTheDocument();

        expect(
            screen.queryByRole("button", {
                name: "Dispatch delivery",
            })
        ).not.toBeInTheDocument();

        expect(
            screen.queryByRole("button", {
                name: "Complete delivery",
            })
        ).not.toBeInTheDocument();
    });
});
