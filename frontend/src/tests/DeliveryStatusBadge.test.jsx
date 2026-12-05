
/**
 * Automated tests for the delivery status badge.
 *
 * These tests verify:
 *     - Human-readable delivery status labels.
 *     - Status-specific styling.
 *     - Unknown status presentation.
 *     - Missing status presentation.
 *     - Status changes following component updates.
 *
 * The component is presentational and does not
 * require authentication or backend connectivity.
 */


import {
    describe,
    expect,
    test,
} from "vitest";

import {
    render,
    screen,
} from "@testing-library/react";

import DeliveryStatusBadge from
    "../components/DeliveryStatusBadge/DeliveryStatusBadge";


// ============================================================
// Supported Delivery Status Presentation
// ============================================================

describe("Delivery status badge presentation", () => {

    test.each([
        [
            "pending",
            "Awaiting driver assignment",
        ],
        [
            "assigned",
            "Driver assigned",
        ],
        [
            "out_for_delivery",
            "Out for delivery",
        ],
        [
            "delivered",
            "Delivered",
        ],
        [
            "cancelled",
            "Cancelled",
        ],
    ])(
        "displays the correct label for %s",
        (status, label) => {

            render(
                <DeliveryStatusBadge
                    status={status}
                />
            );

            expect(
                screen.getByText(label)
            ).toBeInTheDocument();
        }
    );
});


// ============================================================
// Status-Specific Styling
// ============================================================

describe("Delivery status badge styling", () => {

    test.each([
        [
            "pending",
            "Awaiting driver assignment",
        ],
        [
            "assigned",
            "Driver assigned",
        ],
        [
            "out_for_delivery",
            "Out for delivery",
        ],
        [
            "delivered",
            "Delivered",
        ],
        [
            "cancelled",
            "Cancelled",
        ],
    ])(
        "applies status-specific styling for %s",
        (status, label) => {

            render(
                <DeliveryStatusBadge
                    status={status}
                />
            );

            expect(
                screen.getByText(label)
            ).toHaveClass(
                "delivery-status-badge",
                `delivery-status-${status}`
            );
        }
    );
});


// ============================================================
// Unexpected Delivery Statuses
// ============================================================

describe("Unknown delivery status presentation", () => {

    test("displays unexpected statuses in readable form", () => {

        render(
            <DeliveryStatusBadge
                status="waiting_for_pickup"
            />
        );

        expect(
            screen.getByText("Waiting for pickup")
        ).toBeInTheDocument();
    });


    test("applies neutral styling to unexpected statuses", () => {

        render(
            <DeliveryStatusBadge
                status="unexpected_status"
            />
        );

        expect(
            screen.getByText("Unexpected status")
        ).toHaveClass(
            "delivery-status-badge",
            "delivery-status-unknown"
        );
    });


    test.each([
        undefined,
        null,
        "",
    ])(
        "handles missing delivery status %s",
        (status) => {

            render(
                <DeliveryStatusBadge
                    status={status}
                />
            );

            expect(
                screen.getByText("Unknown status")
            ).toHaveClass(
                "delivery-status-badge",
                "delivery-status-unknown"
            );
        }
    );


    test("does not incorrectly classify an omitted status as pending", () => {

        render(<DeliveryStatusBadge />);

        expect(
            screen.getByText("Unknown status")
        ).toBeInTheDocument();

        expect(
            screen.queryByText(
                "Awaiting driver assignment"
            )
        ).not.toBeInTheDocument();
    });
});


// ============================================================
// Delivery Status Changes
// ============================================================

describe("Delivery status badge updates", () => {

    test("updates the label when the delivery status changes", () => {

        const { rerender } = render(
            <DeliveryStatusBadge
                status="pending"
            />
        );

        expect(
            screen.getByText(
                "Awaiting driver assignment"
            )
        ).toBeInTheDocument();

        rerender(
            <DeliveryStatusBadge
                status="assigned"
            />
        );

        expect(
            screen.getByText("Driver assigned")
        ).toBeInTheDocument();

        expect(
            screen.queryByText(
                "Awaiting driver assignment"
            )
        ).not.toBeInTheDocument();
    });


    test("replaces old status styling following progression", () => {

        const { rerender } = render(
            <DeliveryStatusBadge
                status="out_for_delivery"
            />
        );

        rerender(
            <DeliveryStatusBadge
                status="delivered"
            />
        );

        const badge = screen.getByText(
            "Delivered"
        );

        expect(badge).toHaveClass(
            "delivery-status-delivered"
        );

        expect(badge).not.toHaveClass(
            "delivery-status-out_for_delivery"
        );
    });
});
