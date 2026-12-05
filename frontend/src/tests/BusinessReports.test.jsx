// @vitest-environment jsdom

import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, cleanup } from "@testing-library/react";

import BusinessReports from "../pages/AdminDashboard/BusinessReports";

import {
    getRevenueReport,
    getMenuItemReport,
    getOrderStatusReport,
} from "../api/reports";

vi.mock("../api/reports");

vi.mock("../components/LogoutButton/LogoutButton", function () {
    return {
        default: function LogoutButton() {
            return <button>Logout</button>;
        },
    };
});

beforeEach(function () {
    vi.resetAllMocks();

    getRevenueReport.mockResolvedValue({
        restaurants: [
            {
                restaurant_id: 1,
                restaurant_name: "Wasabi Ramen",
                revenue: 150.50,
            },
        ],
    });

    getMenuItemReport.mockResolvedValue({
        items: [
            {
                item_id: "item-1",
                item_name: "Garlic Naan",
                restaurant_id: 1,
                quantity_ordered: 10,
            },
        ],
    });

    getOrderStatusReport.mockResolvedValue({
        status_counts: [
            {
                status: "delivered",
                count: 5,
            },
        ],
    });
});

afterEach(function () {
    cleanup();
});

describe("BusinessReports", function () {

    it("displays restaurant revenue", async function () {
        render(<BusinessReports />);

        expect(
            await screen.findByText("Wasabi Ramen")
        ).toBeTruthy();

        expect(screen.getByText("$150.50")).toBeTruthy();
    });

    it("displays most ordered menu items", async function () {
        render(<BusinessReports />);

        expect(
            await screen.findByText("Garlic Naan")
        ).toBeTruthy();

        expect(screen.getByText("10")).toBeTruthy();
    });

    it("displays order statistics", async function () {
        render(<BusinessReports />);

        expect(
            await screen.findByText("delivered")
        ).toBeTruthy();

        expect(screen.getByText("5")).toBeTruthy();
    });

    it("handles empty report datasets", async function () {
        getRevenueReport.mockResolvedValue({
            restaurants: [],
        });

        getMenuItemReport.mockResolvedValue({
            items: [],
        });

        getOrderStatusReport.mockResolvedValue({
            status_counts: [],
        });

        render(<BusinessReports />);

        expect(
            await screen.findByText("No revenue data available.")
        ).toBeTruthy();

        expect(
            screen.getByText("No menu item data available.")
        ).toBeTruthy();

        expect(
            screen.getByText("No order statistics available.")
        ).toBeTruthy();
    });

    it("displays an error when a report request fails", async function () {
        getRevenueReport.mockRejectedValue(
            new Error("Report request failed")
        );

        render(<BusinessReports />);

        const error = await screen.findByRole("alert");

        expect(error.textContent).toBe("Report request failed");
    });
});
