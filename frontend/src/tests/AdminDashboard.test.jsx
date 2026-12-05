
/**
 * Automated tests for the administrator dashboard
 * and delivery management navigation.
 *
 * These tests verify:
 *     - Restaurant collection retrieval.
 *     - Loading, empty, and error states.
 *     - Restaurant collection refresh.
 *     - Navigation to restaurant order management.
 *     - Administrator delivery management access.
 *     - Administrator route protection.
 *
 * Backend API functions are mocked so the tests
 * do not require persistent application data.
 */


import {
    afterEach,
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

import {
    MemoryRouter,
    Route,
    Routes,
} from "react-router-dom";

import App from "../App";

import AdminDashboard from
    "../pages/AdminDashboard/AdminDashboard";

import { saveSession } from "../auth/session";

import { getRestaurants } from
    "../api/restaurants";

import {
    getRestaurantOrders,
    updateOrderStatus,
} from "../api/orders";

import {
    getEligibleDrivers,
    getOrderDeliveries,
    updateDeliveryStatus,
} from "../api/deliveries";


// ============================================================
// API Mocking
// ============================================================

// Preserve unrelated restaurant API exports used
// by other pages imported through App.jsx.
vi.mock("../api/restaurants", async (importOriginal) => ({

    ...await importOriginal(),

    getRestaurants: vi.fn(),
}));


// Preserve unrelated order API functions used
// throughout the application.
vi.mock("../api/orders", async (importOriginal) => ({

    ...await importOriginal(),

    getRestaurantOrders: vi.fn(),
    updateOrderStatus: vi.fn(),
}));


vi.mock("../api/deliveries", () => ({

    assignDriver: vi.fn(),
    createDelivery: vi.fn(),
    getDelivery: vi.fn(),
    getEligibleDrivers: vi.fn(),
    getOrderDeliveries: vi.fn(),
    updateDeliveryStatus: vi.fn(),
}));

vi.mock("../pages/AdminDashboard/BusinessReports", function () {
    return {
        default: function BusinessReports() {
            return null;
        },
    };
});


// ============================================================
// Representative Test Data
// ============================================================

const RESTAURANTS = [
    {
        id: 1,
        owner_id: "owner-1",
        name: "Bella Italia",
        cuisine: "Italian",
        address: "100 Main Street",
        rating: 4.5,
    },
    {
        id: 2,
        owner_id: "owner-2",
        name: "Sakura Kitchen",
        cuisine: "Japanese",
        address: "200 Main Street",
        rating: 4.8,
    },
];


const ORDER = {
    id: "order-1",
    customer_id: "customer-1",
    restaurant_id: 1,
    status: "ready",
    subtotal: 20,
    total: 20,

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
};


const DELIVERY = {
    id: "delivery-1",
    order_id: "order-1",
    driver_id: "driver-1",
    status: "assigned",
    created_at: "2026-12-04T18:00:00Z",
    updated_at: "2026-12-04T18:30:00Z",
    delivered_at: null,
};


// ============================================================
// Test Authentication
// ============================================================

/**
 * Create a synthetic authentication token and store
 * it using the application's actual session utility.
 *
 * These tokens are used only for frontend route tests.
 */
function signIn(role = "admin") {

    const payload = {
        sub: `${role}-1`,
        role,
        exp: Math.floor(Date.now() / 1000) + 3600,
    };

    const token = [
        "test-header",
        btoa(JSON.stringify(payload)),
        "test-signature",
    ].join(".");

    saveSession(token);

    return token;
}


// ============================================================
// Rendering Utilities
// ============================================================

/**
 * Render the administrator dashboard independently.
 */
function renderDashboard() {

    return render(
        <MemoryRouter initialEntries={["/admin"]}>
            <Routes>

                <Route
                    path="/admin"
                    element={<AdminDashboard />}
                />

            </Routes>
        </MemoryRouter>
    );
}


/**
 * Render the actual application routing configuration
 * at a specified browser location.
 */
function renderApplication(path = "/admin") {

    window.history.replaceState(
        {},
        "",
        path
    );

    return render(<App />);
}


// ============================================================
// Test Initialization and Cleanup
// ============================================================

beforeEach(() => {

    vi.resetAllMocks();

    sessionStorage.clear();

    getRestaurants.mockResolvedValue(
        RESTAURANTS
    );

    getRestaurantOrders.mockResolvedValue([
        ORDER,
    ]);

    getOrderDeliveries.mockResolvedValue([]);

    getEligibleDrivers.mockResolvedValue([
        {
            id: "driver-1",
            name: "Driver One",
        },
    ]);
});


afterEach(() => {

    sessionStorage.clear();

    window.history.replaceState(
        {},
        "",
        "/"
    );
});


// ============================================================
// Administrator Dashboard Presentation
// ============================================================

describe("Administrator dashboard presentation", () => {

    test("displays the administrator dashboard heading", async () => {

        renderDashboard();

        expect(
            screen.getByRole("heading", {
                name: "Administrator Dashboard",
            })
        ).toBeInTheDocument();

        await screen.findByText("Bella Italia");
    });


    test("retrieves the restaurant collection", async () => {

        renderDashboard();

        await screen.findByText("Bella Italia");

        expect(
            getRestaurants
        ).toHaveBeenCalledTimes(1);
    });


    test("displays restaurants associated with different owners", async () => {

        renderDashboard();

        expect(
            await screen.findByText("Bella Italia")
        ).toBeInTheDocument();

        expect(
            screen.getByText("Sakura Kitchen")
        ).toBeInTheDocument();
    });


    test("displays restaurant information", async () => {

        renderDashboard();

        await screen.findByText("Bella Italia");

        expect(
            screen.getByText("Italian")
        ).toBeInTheDocument();

        expect(
            screen.getByText("100 Main Street")
        ).toBeInTheDocument();

        expect(
            screen.getByText("Rating: 4.5")
        ).toBeInTheDocument();
    });


    test("provides an order management link for each restaurant", async () => {

        renderDashboard();

        const links = await screen.findAllByRole(
            "link",
            {
                name: /manage orders and deliveries/i,
            }
        );

        expect(links).toHaveLength(2);

        expect(links[0]).toHaveAttribute(
            "href",
            "/admin/restaurants/1/orders"
        );

        expect(links[1]).toHaveAttribute(
            "href",
            "/admin/restaurants/2/orders"
        );
    });
});


// ============================================================
// Dashboard Loading and Empty States
// ============================================================

describe("Administrator dashboard retrieval states", () => {

    test("displays loading information during retrieval", async () => {

        let finishRetrieval;

        getRestaurants.mockReturnValue(
            new Promise((resolve) => {

                finishRetrieval = resolve;
            })
        );

        renderDashboard();

        expect(
            screen.getByText("Loading restaurants...")
        ).toBeInTheDocument();

        expect(
            screen.getByRole("button", {
                name: "Refreshing...",
            })
        ).toBeDisabled();

        await act(async () => {

            finishRetrieval(RESTAURANTS);
        });

        expect(
            screen.getByText("Bella Italia")
        ).toBeInTheDocument();

        expect(
            screen.getByRole("button", {
                name: "Refresh restaurants",
            })
        ).toBeEnabled();
    });


    test("displays an empty state when no restaurants exist", async () => {

        getRestaurants.mockResolvedValue([]);

        renderDashboard();

        expect(
            await screen.findByText(
                "No restaurants available"
            )
        ).toBeInTheDocument();

        expect(
            screen.queryByRole("link", {
                name: /manage orders and deliveries/i,
            })
        ).not.toBeInTheDocument();
    });


    test("displays restaurant retrieval errors", async () => {

        getRestaurants.mockRejectedValue(
            new Error("Failed to load restaurants")
        );

        renderDashboard();

        expect(
            await screen.findByRole("alert")
        ).toHaveTextContent(
            "Failed to load restaurants"
        );
    });


    test("recovers from retrieval errors after refresh", async () => {

        const user = userEvent.setup();

        getRestaurants
            .mockRejectedValueOnce(
                new Error("Network unavailable")
            )
            .mockResolvedValueOnce(
                RESTAURANTS
            );

        renderDashboard();

        await screen.findByRole("alert");

        await user.click(
            screen.getByRole("button", {
                name: "Refresh restaurants",
            })
        );

        expect(
            await screen.findByText("Bella Italia")
        ).toBeInTheDocument();

        expect(
            screen.queryByRole("alert")
        ).not.toBeInTheDocument();
    });


    test("displays newly retrieved restaurants after refresh", async () => {

        const user = userEvent.setup();

        getRestaurants
            .mockResolvedValueOnce([
                RESTAURANTS[0],
            ])
            .mockResolvedValueOnce(
                RESTAURANTS
            );

        renderDashboard();

        await screen.findByText("Bella Italia");

        expect(
            screen.queryByText("Sakura Kitchen")
        ).not.toBeInTheDocument();

        await user.click(
            screen.getByRole("button", {
                name: "Refresh restaurants",
            })
        );

        expect(
            await screen.findByText("Sakura Kitchen")
        ).toBeInTheDocument();

        expect(
            getRestaurants
        ).toHaveBeenCalledTimes(2);
    });
});


// ============================================================
// Administrator Order Management Navigation
// ============================================================

describe("Administrator order management integration", () => {

    test("opens restaurant orders from the administrator dashboard", async () => {

        const user = userEvent.setup();

        signIn();

        renderApplication();

        const restaurant = await screen.findByText(
            "Bella Italia"
        );

        const restaurantCard = restaurant.closest(
            "article"
        );

        await user.click(
            within(restaurantCard).getByRole("link", {
                name: /manage orders and deliveries/i,
            })
        );

        expect(
            await screen.findByRole("heading", {
                name: "Restaurant Orders",
            })
        ).toBeInTheDocument();

        expect(
            getRestaurantOrders
        ).toHaveBeenCalledWith("1");

        expect(
            await screen.findByRole("region", {
                name: "Delivery management",
            })
        ).toBeInTheDocument();

        expect(
            window.location.pathname
        ).toBe(
            "/admin/restaurants/1/orders"
        );
    });


    test("provides navigation back to the administrator dashboard", async () => {

        const user = userEvent.setup();

        signIn();

        renderApplication(
            "/admin/restaurants/1/orders"
        );

        await user.click(
            await screen.findByRole("link", {
                name: /back to administrator dashboard/i,
            })
        );

        expect(
            await screen.findByRole("heading", {
                name: "Administrator Dashboard",
            })
        ).toBeInTheDocument();
    });


    test("allows administrators to dispatch assigned deliveries", async () => {

        const user = userEvent.setup();

        signIn();

        getOrderDeliveries.mockResolvedValue([
            DELIVERY,
        ]);

        updateDeliveryStatus.mockResolvedValue({
            ...DELIVERY,
            status: "out_for_delivery",
        });

        const { container } = renderApplication(
            "/admin/restaurants/1/orders"
        );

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
        });

        expect(
            updateOrderStatus
        ).not.toHaveBeenCalled();
    });
});


// ============================================================
// Administrator Route Protection
// ============================================================

describe("Administrator delivery route protection", () => {

    test("redirects unauthenticated users to login", async () => {

        renderApplication(
            "/admin/restaurants/1/orders"
        );

        await waitFor(() => {

            expect(
                window.location.pathname
            ).toBe("/");
        });

        expect(
            getRestaurantOrders
        ).not.toHaveBeenCalled();

        expect(
            getOrderDeliveries
        ).not.toHaveBeenCalled();
    });


    test("prevents customers from accessing administrator order management", async () => {

        signIn("customer");

        renderApplication(
            "/admin/restaurants/1/orders"
        );

        await waitFor(() => {

            expect(
                window.location.pathname
            ).toBe("/restaurants");
        });

        expect(
            getRestaurantOrders
        ).not.toHaveBeenCalled();

        expect(
            screen.queryByRole("region", {
                name: "Delivery management",
            })
        ).not.toBeInTheDocument();
    });


    test("prevents restaurant owners from accessing administrator order management", async () => {

        signIn("restaurant_owner");

        renderApplication(
            "/admin/restaurants/1/orders"
        );

        await waitFor(() => {

            expect(
                window.location.pathname
            ).toBe("/owner/restaurants");
        });

        expect(
            getRestaurantOrders
        ).not.toHaveBeenCalled();

        expect(
            screen.queryByRole("region", {
                name: "Delivery management",
            })
        ).not.toBeInTheDocument();
    });
});
