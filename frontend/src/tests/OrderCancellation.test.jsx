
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

import { MemoryRouter } from "react-router-dom";

import OrderHistory from "../pages/OrderHistory/OrderHistory";

import { cancelOrder, getOrderHistory } from "../api/orders";
import { canCancelOrder } from "../utils/orderStatus";

// Mock the order API so no backend is required.
vi.mock("../api/orders", () => ({
    getOrderHistory: vi.fn(),
    cancelOrder: vi.fn(),
}));

function makeOrder(id, status) {
    const order = {
        id,
        customer_id: "customer1",
        restaurant_id: 7,
        items: [
            {
                item_id: `${id}-item`,
                name: "Margherita Pizza",
                description: "Tomato and mozzarella",
                quantity: 1,
                unit_price: 16.99,
                total_price: 16.99,
            },
        ],
        subtotal: 16.99,
        total: 16.99,
    };

    if (status !== undefined) {
        order.status = status;
    }

    return order;
}

function renderOrderHistory() {
    return render(
        <MemoryRouter initialEntries={["/orders"]}>
            <OrderHistory />
        </MemoryRouter>
    );
}

describe("canCancelOrder", () => {
    test.each(["placed", "confirmed"])(
        "allows cancelling a %s order",
        (status) => {
            expect(canCancelOrder(status)).toBe(true);
        }
    );

    test("treats an order without a status as placed", () => {
        expect(canCancelOrder(undefined)).toBe(true);
        expect(canCancelOrder(null)).toBe(true);
    });

    test.each([
        "preparing",
        "ready",
        "out_for_delivery",
        "delivered",
        "cancelled",
    ])("does not allow cancelling a %s order", (status) => {
        expect(canCancelOrder(status)).toBe(false);
    });

    test("does not allow cancelling an unknown status", () => {
        expect(canCancelOrder("banana")).toBe(false);
    });
});

describe("Cancel order button", () => {
    beforeEach(() => {
        vi.resetAllMocks();
    });

    test.each(["placed", "confirmed"])(
        "is shown for a %s order",
        async (status) => {
            getOrderHistory.mockResolvedValue([
                makeOrder("order-1", status),
            ]);

            renderOrderHistory();

            expect(
                await screen.findByRole("button", {
                    name: "Cancel Order",
                })
            ).toBeInTheDocument();
        }
    );

    test("is shown for an order without a status", async () => {
        getOrderHistory.mockResolvedValue([makeOrder("order-1")]);

        renderOrderHistory();

        expect(
            await screen.findByRole("button", {
                name: "Cancel Order",
            })
        ).toBeInTheDocument();
    });

    test.each([
        "preparing",
        "ready",
        "out_for_delivery",
        "delivered",
        "cancelled",
    ])("is hidden for a %s order", async (status) => {
        getOrderHistory.mockResolvedValue([
            makeOrder("order-1", status),
        ]);

        renderOrderHistory();

        await screen.findByText("order-1");

        expect(
            screen.queryByRole("button", { name: "Cancel Order" })
        ).not.toBeInTheDocument();
    });

    test("shows the Cancelled status for a cancelled order", async () => {
        getOrderHistory.mockResolvedValue([
            makeOrder("order-1", "cancelled"),
        ]);

        renderOrderHistory();

        const card = await screen.findByRole("article");

        expect(within(card).getByText("Cancelled")).toBeInTheDocument();
    });

    test("only shows the button on orders that can be cancelled", async () => {
        getOrderHistory.mockResolvedValue([
            makeOrder("order-1", "placed"),
            makeOrder("order-2", "preparing"),
        ]);

        renderOrderHistory();

        await screen.findByText("order-1");

        expect(
            screen.getAllByRole("button", { name: "Cancel Order" })
        ).toHaveLength(1);
    });
});

describe("Cancelling an order", () => {
    beforeEach(() => {
        vi.resetAllMocks();
    });

    test("sends the cancel request for that order", async () => {
        const user = userEvent.setup();

        getOrderHistory.mockResolvedValue([
            makeOrder("order-1", "placed"),
            makeOrder("order-2", "confirmed"),
        ]);
        cancelOrder.mockResolvedValue({
            id: "order-2",
            status: "cancelled",
        });

        renderOrderHistory();

        const cards = await screen.findAllByRole("article");

        await user.click(
            within(cards[1]).getByRole("button", {
                name: "Cancel Order",
            })
        );

        expect(cancelOrder).toHaveBeenCalledOnce();
        expect(cancelOrder).toHaveBeenCalledWith("order-2");
    });

    test("shows the order as cancelled and removes the button", async () => {
        const user = userEvent.setup();

        getOrderHistory.mockResolvedValue([
            makeOrder("order-1", "placed"),
        ]);
        cancelOrder.mockResolvedValue({
            id: "order-1",
            status: "cancelled",
        });

        renderOrderHistory();

        await user.click(
            await screen.findByRole("button", {
                name: "Cancel Order",
            })
        );

        const card = screen.getByRole("article");

        expect(
            await within(card).findByText("Cancelled")
        ).toBeInTheDocument();

        expect(
            screen.queryByRole("button", { name: "Cancel Order" })
        ).not.toBeInTheDocument();
    });

    test("keeps the cancelled order in the list", async () => {
        const user = userEvent.setup();

        getOrderHistory.mockResolvedValue([
            makeOrder("order-1", "placed"),
            makeOrder("order-2", "placed"),
        ]);
        cancelOrder.mockResolvedValue({
            id: "order-1",
            status: "cancelled",
        });

        renderOrderHistory();

        const cards = await screen.findAllByRole("article");

        await user.click(
            within(cards[0]).getByRole("button", {
                name: "Cancel Order",
            })
        );

        await waitFor(() => {
            expect(
                within(cards[0]).getByText("Cancelled")
            ).toBeInTheDocument();
        });

        expect(screen.getAllByRole("article")).toHaveLength(2);
        expect(screen.getByText("order-1")).toBeInTheDocument();
        expect(screen.getByText("order-2")).toBeInTheDocument();
    });

    test("leaves other orders alone", async () => {
        const user = userEvent.setup();

        getOrderHistory.mockResolvedValue([
            makeOrder("order-1", "placed"),
            makeOrder("order-2", "placed"),
        ]);
        cancelOrder.mockResolvedValue({
            id: "order-1",
            status: "cancelled",
        });

        renderOrderHistory();

        const cards = await screen.findAllByRole("article");

        await user.click(
            within(cards[0]).getByRole("button", {
                name: "Cancel Order",
            })
        );

        await waitFor(() => {
            expect(
                within(cards[0]).getByText("Cancelled")
            ).toBeInTheDocument();
        });

        expect(
            within(cards[1]).getByRole("button", {
                name: "Cancel Order",
            })
        ).toBeEnabled();
    });

    test("disables the button while the request is running", async () => {
        const user = userEvent.setup();

        getOrderHistory.mockResolvedValue([
            makeOrder("order-1", "placed"),
        ]);
        cancelOrder.mockReturnValue(new Promise(() => {}));

        renderOrderHistory();

        await user.click(
            await screen.findByRole("button", {
                name: "Cancel Order",
            })
        );

        expect(
            screen.getByRole("button", { name: "Cancelling..." })
        ).toBeDisabled();
    });

    test("shows the backend's reason when cancelling fails", async () => {
        const user = userEvent.setup();

        getOrderHistory.mockResolvedValue([
            makeOrder("order-1", "placed"),
        ]);
        cancelOrder.mockRejectedValue(
            new Error("Order cannot be cancelled because it is preparing")
        );

        renderOrderHistory();

        await user.click(
            await screen.findByRole("button", {
                name: "Cancel Order",
            })
        );

        expect(
            await screen.findByRole("alert")
        ).toHaveTextContent(
            "Order cannot be cancelled because it is preparing"
        );
    });

    test("keeps the order unchanged and lets the customer retry after an error", async () => {
        const user = userEvent.setup();

        getOrderHistory.mockResolvedValue([
            makeOrder("order-1", "placed"),
        ]);
        cancelOrder.mockRejectedValue(new Error("Something went wrong"));

        renderOrderHistory();

        await user.click(
            await screen.findByRole("button", {
                name: "Cancel Order",
            })
        );

        await screen.findByRole("alert");

        const card = screen.getByRole("article");

        expect(within(card).getByText("Placed")).toBeInTheDocument();
        expect(
            screen.getByRole("button", { name: "Cancel Order" })
        ).toBeEnabled();
    });

    test("clears an earlier error when the retry succeeds", async () => {
        const user = userEvent.setup();

        getOrderHistory.mockResolvedValue([
            makeOrder("order-1", "placed"),
        ]);
        cancelOrder
            .mockRejectedValueOnce(new Error("Something went wrong"))
            .mockResolvedValueOnce({
                id: "order-1",
                status: "cancelled",
            });

        renderOrderHistory();

        const button = await screen.findByRole("button", {
            name: "Cancel Order",
        });

        await user.click(button);
        await screen.findByRole("alert");

        await user.click(
            screen.getByRole("button", { name: "Cancel Order" })
        );

        await waitFor(() => {
            expect(
                screen.queryByRole("alert")
            ).not.toBeInTheDocument();
        });

        expect(screen.getByText("Cancelled")).toBeInTheDocument();
    });
});
