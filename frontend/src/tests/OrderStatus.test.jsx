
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

// Mock the order API so no backend is required.
vi.mock("../api/orders", () => ({
    getOrder: vi.fn(),
    getOrderHistory: vi.fn(),
    getOrderStatus: vi.fn(),
    checkout: vi.fn(),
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
