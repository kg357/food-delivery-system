
/**
 * Automated tests for delivery lifecycle utilities.
 *
 * These tests verify:
 *     - Supported delivery statuses.
 *     - Human-readable status labels.
 *     - Active and terminal status classifications.
 *     - Current delivery selection.
 *     - Delivery creation eligibility.
 *     - Driver assignment eligibility.
 *     - Delivery status action availability.
 *     - Associated order status synchronization.
 *     - Delivery timestamp presentation.
 *
 * These utilities determine which frontend controls
 * are presented to users. The backend remains responsible
 * for enforcing actual business rules and authorization.
 */


import {
    describe,
    expect,
    test,
} from "vitest";

import {
    ACTIVE_DELIVERY_STATUSES,
    ALLOWED_DELIVERY_STATUS_UPDATES,
    ASSIGNABLE_DELIVERY_STATUSES,
    DELIVERY_ACTION_LABELS,
    DELIVERY_ELIGIBLE_ORDER_STATUSES,
    DELIVERY_STATUS,
    DELIVERY_STATUS_LABELS,
    TERMINAL_DELIVERY_STATUSES,
    canAssignDriver,
    canCreateDelivery,
    formatDeliveryStatus,
    formatDeliveryTimestamp,
    getActiveDelivery,
    getCurrentDelivery,
    getDeliveryStatusActions,
    getSynchronizedOrderStatus,
    isActiveDelivery,
    isTerminalDelivery,
} from "../utils/deliveryStatus";


// ============================================================
// Test Data
// ============================================================

const ORDER_STATUSES = [
    "placed",
    "confirmed",
    "preparing",
    "ready",
    "out_for_delivery",
    "delivered",
    "cancelled",
];

const DELIVERY_STATUSES = [
    "pending",
    "assigned",
    "out_for_delivery",
    "delivered",
    "cancelled",
];


/**
 * Construct a representative delivery record.
 */
function makeDelivery(overrides = {}) {

    return {
        id: "delivery-1",
        order_id: "order-1",
        driver_id: null,
        status: DELIVERY_STATUS.PENDING,
        created_at: "2026-12-04T18:00:00Z",
        updated_at: "2026-12-04T18:00:00Z",
        delivered_at: null,
        ...overrides,
    };
}


// ============================================================
// Delivery Status Definitions
// ============================================================

describe("Delivery status definitions", () => {

    test("includes every supported delivery status", () => {

        expect(
            Object.values(DELIVERY_STATUS)
        ).toEqual(DELIVERY_STATUSES);
    });


    test("provides a label for every supported status", () => {

        expect(
            Object.keys(DELIVERY_STATUS_LABELS)
        ).toEqual(DELIVERY_STATUSES);
    });


    test("defines the correct active delivery statuses", () => {

        expect(ACTIVE_DELIVERY_STATUSES).toEqual([
            "pending",
            "assigned",
            "out_for_delivery",
        ]);
    });


    test("defines the correct terminal delivery statuses", () => {

        expect(TERMINAL_DELIVERY_STATUSES).toEqual([
            "delivered",
            "cancelled",
        ]);
    });


    test("defines the correct assignable delivery statuses", () => {

        expect(ASSIGNABLE_DELIVERY_STATUSES).toEqual([
            "pending",
            "assigned",
        ]);
    });


    test("defines the eligible order statuses", () => {

        expect(
            DELIVERY_ELIGIBLE_ORDER_STATUSES
        ).toEqual([
            "confirmed",
            "preparing",
            "ready",
        ]);
    });


    test("provides labels for supported lifecycle actions", () => {

        expect(DELIVERY_ACTION_LABELS).toEqual({
            out_for_delivery: "Dispatch delivery",
            delivered: "Complete delivery",
            cancelled: "Cancel delivery",
        });
    });


    test("excludes assignment from general status updates", () => {

        const actions = Object.values(
            ALLOWED_DELIVERY_STATUS_UPDATES
        ).flat();

        expect(actions).not.toContain("assigned");
    });
});


// ============================================================
// Delivery Status Presentation
// ============================================================

describe("Delivery status presentation", () => {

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
        "formats %s as %s",
        (status, label) => {

            expect(
                formatDeliveryStatus(status)
            ).toBe(label);
        }
    );


    test.each([
        undefined,
        null,
        "",
    ])(
        "displays an unknown label for missing status %s",
        (status) => {

            expect(
                formatDeliveryStatus(status)
            ).toBe("Unknown status");
        }
    );


    test("formats unexpected statuses without hiding them", () => {

        expect(
            formatDeliveryStatus("waiting_for_pickup")
        ).toBe("Waiting for pickup");
    });


    test("does not resolve inherited object properties as labels", () => {

        expect(
            formatDeliveryStatus("constructor")
        ).toBe("Constructor");
    });
});


// ============================================================
// Active and Terminal Status Classification
// ============================================================

describe("Delivery status classification", () => {

    test.each([
        ["pending", true],
        ["assigned", true],
        ["out_for_delivery", true],
        ["delivered", false],
        ["cancelled", false],
        ["unknown", false],
        [undefined, false],
    ])(
        "classifies %s as active: %s",
        (status, expected) => {

            expect(
                isActiveDelivery(status)
            ).toBe(expected);
        }
    );


    test.each([
        ["pending", false],
        ["assigned", false],
        ["out_for_delivery", false],
        ["delivered", true],
        ["cancelled", true],
        ["unknown", false],
        [undefined, false],
    ])(
        "classifies %s as terminal: %s",
        (status, expected) => {

            expect(
                isTerminalDelivery(status)
            ).toBe(expected);
        }
    );
});


// ============================================================
// Delivery Record Selection
// ============================================================

describe("Active delivery selection", () => {

    test.each([
        "pending",
        "assigned",
        "out_for_delivery",
    ])(
        "selects a delivery with status %s",
        (status) => {

            const active = makeDelivery({
                id: "active-delivery",
                status,
            });

            const historical = makeDelivery({
                id: "historical-delivery",
                status: "cancelled",
            });

            expect(
                getActiveDelivery([
                    historical,
                    active,
                ])
            ).toBe(active);
        }
    );


    test("ignores terminal delivery records", () => {

        expect(
            getActiveDelivery([
                makeDelivery({
                    status: "cancelled",
                }),
                makeDelivery({
                    status: "delivered",
                }),
            ])
        ).toBeNull();
    });


    test("handles an empty delivery collection", () => {

        expect(
            getActiveDelivery([])
        ).toBeNull();
    });


    test("handles an omitted delivery collection", () => {

        expect(
            getActiveDelivery()
        ).toBeNull();
    });
});


describe("Current delivery selection", () => {

    test("prioritizes active deliveries over historical records", () => {

        const historical = makeDelivery({
            id: "historical-delivery",
            status: "cancelled",
        });

        const active = makeDelivery({
            id: "active-delivery",
            status: "assigned",
        });

        expect(
            getCurrentDelivery([
                historical,
                active,
            ])
        ).toBe(active);
    });


    test("selects the latest historical record when none is active", () => {

        const latest = makeDelivery({
            id: "delivery-2",
            status: "delivered",
        });

        const older = makeDelivery({
            id: "delivery-1",
            status: "cancelled",
        });

        // The backend returns records newest first.
        expect(
            getCurrentDelivery([
                latest,
                older,
            ])
        ).toBe(latest);
    });


    test("returns null for an empty collection", () => {

        expect(
            getCurrentDelivery([])
        ).toBeNull();
    });


    test("returns null for an omitted collection", () => {

        expect(
            getCurrentDelivery()
        ).toBeNull();
    });
});


// ============================================================
// Delivery Creation Eligibility
// ============================================================

describe("Delivery creation eligibility", () => {

    test.each([
        ["placed", false],
        ["confirmed", true],
        ["preparing", true],
        ["ready", true],
        ["out_for_delivery", false],
        ["delivered", false],
        ["cancelled", false],
        ["unknown", false],
        [undefined, false],
    ])(
        "allows creation for order status %s: %s",
        (status, expected) => {

            expect(
                canCreateDelivery(status, [])
            ).toBe(expected);
        }
    );


    test.each([
        "pending",
        "assigned",
        "out_for_delivery",
    ])(
        "prevents creation when an existing delivery is %s",
        (status) => {

            const deliveries = [
                makeDelivery({
                    status,
                }),
            ];

            expect(
                canCreateDelivery(
                    "ready",
                    deliveries
                )
            ).toBe(false);
        }
    );


    test("allows replacement of a cancelled delivery", () => {

        const deliveries = [
            makeDelivery({
                status: "cancelled",
            }),
        ];

        expect(
            canCreateDelivery(
                "ready",
                deliveries
            )
        ).toBe(true);
    });


    test("does not allow replacement for a cancelled order", () => {

        const deliveries = [
            makeDelivery({
                status: "cancelled",
            }),
        ];

        expect(
            canCreateDelivery(
                "cancelled",
                deliveries
            )
        ).toBe(false);
    });


    test("does not create another delivery for a delivered order", () => {

        const deliveries = [
            makeDelivery({
                status: "delivered",
            }),
        ];

        expect(
            canCreateDelivery(
                "delivered",
                deliveries
            )
        ).toBe(false);
    });


    test("handles an omitted delivery collection", () => {

        expect(
            canCreateDelivery("ready")
        ).toBe(true);
    });
});


// ============================================================
// Driver Assignment Eligibility
// ============================================================

describe("Driver assignment eligibility", () => {

    // Test every combination of supported delivery
    // and order statuses.
    const assignmentCases = DELIVERY_STATUSES.flatMap(
        (deliveryStatus) =>

            ORDER_STATUSES.map((orderStatus) => {

                const expected = (
                    ["pending", "assigned"].includes(
                        deliveryStatus
                    )
                    && [
                        "confirmed",
                        "preparing",
                        "ready",
                    ].includes(orderStatus)
                );

                return [
                    deliveryStatus,
                    orderStatus,
                    expected,
                ];
            })
    );


    test.each(assignmentCases)(
        "delivery %s with order %s permits assignment: %s",
        (
            deliveryStatus,
            orderStatus,
            expected
        ) => {

            const delivery = makeDelivery({
                status: deliveryStatus,
            });

            expect(
                canAssignDriver(
                    delivery,
                    orderStatus
                )
            ).toBe(expected);
        }
    );


    test("allows reassignment of an assigned driver", () => {

        const delivery = makeDelivery({
            status: "assigned",
            driver_id: "driver-1",
        });

        expect(
            canAssignDriver(
                delivery,
                "ready"
            )
        ).toBe(true);
    });


    test("rejects assignment without a delivery", () => {

        expect(
            canAssignDriver(
                null,
                "ready"
            )
        ).toBe(false);
    });


    test("rejects unknown delivery statuses", () => {

        expect(
            canAssignDriver(
                makeDelivery({
                    status: "unknown",
                }),
                "ready"
            )
        ).toBe(false);
    });
});


// ============================================================
// Delivery Lifecycle Action Availability
// ============================================================

describe("Pending delivery actions", () => {

    test.each(ORDER_STATUSES)(
        "permits only cancellation for order status %s",
        (orderStatus) => {

            expect(
                getDeliveryStatusActions(
                    makeDelivery(),
                    orderStatus
                )
            ).toEqual([
                "cancelled",
            ]);
        }
    );
});


describe("Assigned delivery actions", () => {

    test("permits dispatch when the order is ready and a driver is assigned", () => {

        const delivery = makeDelivery({
            status: "assigned",
            driver_id: "driver-1",
        });

        expect(
            getDeliveryStatusActions(
                delivery,
                "ready"
            )
        ).toEqual([
            "out_for_delivery",
            "cancelled",
        ]);
    });


    test.each(
        ORDER_STATUSES.filter(
            (status) => status !== "ready"
        )
    )(
        "prevents dispatch when the order is %s",
        (orderStatus) => {

            const delivery = makeDelivery({
                status: "assigned",
                driver_id: "driver-1",
            });

            expect(
                getDeliveryStatusActions(
                    delivery,
                    orderStatus
                )
            ).toEqual([
                "cancelled",
            ]);
        }
    );


    test.each([
        null,
        undefined,
        "",
    ])(
        "prevents dispatch without a driver: %s",
        (driverId) => {

            const delivery = makeDelivery({
                status: "assigned",
                driver_id: driverId,
            });

            expect(
                getDeliveryStatusActions(
                    delivery,
                    "ready"
                )
            ).toEqual([
                "cancelled",
            ]);
        }
    );
});


describe("Dispatched delivery actions", () => {

    test("permits completion of a dispatched delivery", () => {

        const delivery = makeDelivery({
            status: "out_for_delivery",
            driver_id: "driver-1",
        });

        expect(
            getDeliveryStatusActions(
                delivery,
                "out_for_delivery"
            )
        ).toEqual([
            "delivered",
        ]);
    });


    test.each(
        ORDER_STATUSES.filter(
            (status) => status !== "out_for_delivery"
        )
    )(
        "prevents completion when the order is %s",
        (orderStatus) => {

            const delivery = makeDelivery({
                status: "out_for_delivery",
                driver_id: "driver-1",
            });

            expect(
                getDeliveryStatusActions(
                    delivery,
                    orderStatus
                )
            ).toEqual([]);
        }
    );


    test("prevents completion without a driver association", () => {

        const delivery = makeDelivery({
            status: "out_for_delivery",
            driver_id: null,
        });

        expect(
            getDeliveryStatusActions(
                delivery,
                "out_for_delivery"
            )
        ).toEqual([]);
    });


    test("does not permit cancellation after dispatch", () => {

        const delivery = makeDelivery({
            status: "out_for_delivery",
            driver_id: "driver-1",
        });

        expect(
            getDeliveryStatusActions(
                delivery,
                "out_for_delivery"
            )
        ).not.toContain("cancelled");
    });
});


describe("Terminal and unknown delivery actions", () => {

    test.each([
        "delivered",
        "cancelled",
        "unknown",
        "constructor",
    ])(
        "does not permit further actions for status %s",
        (status) => {

            const delivery = makeDelivery({
                status,
                driver_id: "driver-1",
            });

            expect(
                getDeliveryStatusActions(
                    delivery,
                    "ready"
                )
            ).toEqual([]);
        }
    );


    test("does not permit actions without a delivery", () => {

        expect(
            getDeliveryStatusActions(
                null,
                "ready"
            )
        ).toEqual([]);
    });
});


// ============================================================
// Associated Order Status Synchronization
// ============================================================

describe("Delivery and order status synchronization", () => {

    test("synchronizes the order after dispatch", () => {

        expect(
            getSynchronizedOrderStatus(
                "out_for_delivery",
                "ready"
            )
        ).toBe("out_for_delivery");
    });


    test("synchronizes the order after delivery completion", () => {

        expect(
            getSynchronizedOrderStatus(
                "delivered",
                "out_for_delivery"
            )
        ).toBe("delivered");
    });


    test.each([
        "pending",
        "assigned",
        "cancelled",
        "unknown",
        undefined,
    ])(
        "preserves the existing order status for delivery status %s",
        (deliveryStatus) => {

            expect(
                getSynchronizedOrderStatus(
                    deliveryStatus,
                    "ready"
                )
            ).toBe("ready");
        }
    );
});


// ============================================================
// Delivery Timestamp Presentation
// ============================================================

describe("Delivery timestamp presentation", () => {

    test("formats a valid ISO timestamp in local time", () => {

        const timestamp =
            "2026-12-04T18:00:00Z";

        const expected = new Date(
            timestamp
        ).toLocaleString(undefined, {
            dateStyle: "medium",
            timeStyle: "short",
        });

        expect(
            formatDeliveryTimestamp(timestamp)
        ).toBe(expected);
    });


    test("supports timestamps with explicit UTC offsets", () => {

        const timestamp =
            "2026-12-04T10:00:00-08:00";

        const expected = new Date(
            timestamp
        ).toLocaleString(undefined, {
            dateStyle: "medium",
            timeStyle: "short",
        });

        expect(
            formatDeliveryTimestamp(timestamp)
        ).toBe(expected);
    });


    test.each([
        null,
        undefined,
        "",
        "   ",
        "invalid timestamp",
        123456,
        true,
        false,
        {},
    ])(
        "rejects invalid or missing timestamp %s",
        (timestamp) => {

            expect(
                formatDeliveryTimestamp(timestamp)
            ).toBeNull();
        }
    );
});
