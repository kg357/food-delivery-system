
/**
 * Main application routing configuration.
 *
 * Routes are organized into:
 *     - Public authentication routes.
 *     - Administrator routes.
 *     - Customer routes.
 *     - Restaurant owner routes.
 *
 * Protected routes restrict frontend navigation
 * according to the authenticated account's role.
 *
 * Backend authentication and authorization remain
 * responsible for protecting persistent resources.
 */


import {
    BrowserRouter,
    Routes,
    Route,
} from "react-router-dom";


// ============================================================
// Public Authentication Pages
// ============================================================

import Login from "./pages/Login/Login";
import Register from "./pages/Register/Register";


// ============================================================
// Administrator Pages
// ============================================================

import AdminDashboard from
    "./pages/AdminDashboard/AdminDashboard";


// ============================================================
// Customer Pages
// ============================================================

import RestaurantList from
    "./pages/RestaurantList/RestaurantList";

import RestaurantDetails from
    "./pages/RestaurantDetails/RestaurantDetails";

import MenuItemDetails from
    "./pages/MenuItemDetails/MenuItemDetails";

import CustomerProfile from
    "./pages/CustomerProfile/CustomerProfile";

import Cart from "./pages/Cart/Cart";

import OrderConfirmation from
    "./pages/OrderConfirmation/OrderConfirmation";

import OrderHistory from
    "./pages/OrderHistory/OrderHistory";


// ============================================================
// Restaurant Owner and Shared Staff Pages
// ============================================================

import CreateRestaurant from
    "./pages/CreateRestaurant/CreateRestaurant";

import OwnerOrders from
    "./pages/OwnerOrders/OwnerOrders";

import OwnerDashboard from
    "./pages/OwnerDashboard/OwnerDashboard";

import OwnerRestaurantDetails from
    "./pages/OwnerRestaurantDetails/OwnerRestaurantDetails";

import EditMenuItem from
    "./pages/EditMenuItem/EditMenuItem";

import AddMenuItem from
    "./pages/AddMenuItem/AddMenuItem";


// ============================================================
// Shared Authentication Components
// ============================================================

import ProtectedRoute from
    "./components/ProtectedRoute/ProtectedRoute";

import "./App.css";


// ============================================================
// Application Routing
// ============================================================

function App() {

    return (
        <BrowserRouter>

            <Routes>


                {/* ============================================
                    Public Authentication Routes
                    ============================================ */}

                <Route
                    path="/"
                    element={<Login />}
                />

                <Route
                    path="/register"
                    element={<Register />}
                />


                {/* ============================================
                    Administrator Routes
                    ============================================ */}

                <Route
                    element={
                        <ProtectedRoute
                            allowedRoles={["admin"]}
                        />
                    }
                >

                    <Route
                        path="/admin"
                        element={<AdminDashboard />}
                    />

                    <Route
                        path="/admin/restaurants/:id/orders"
                        element={
                            <OwnerOrders isAdmin={true} />
                        }
                    />

                </Route>


                {/* ============================================
                    Customer Routes
                    ============================================ */}

                <Route
                    element={
                        <ProtectedRoute
                            allowedRoles={["customer"]}
                        />
                    }
                >

                    <Route
                        path="/cart"
                        element={<Cart />}
                    />

                    <Route
                        path="/orders"
                        element={<OrderHistory />}
                    />

                    <Route
                        path="/orders/:orderId"
                        element={<OrderConfirmation />}
                    />

                    <Route
                        path="/account"
                        element={<CustomerProfile />}
                    />

                    <Route
                        path="/restaurants"
                        element={<RestaurantList />}
                    />

                    <Route
                        path="/restaurants/:id"
                        element={<RestaurantDetails />}
                    />

                    <Route
                        path="/restaurants/:id/menu/:itemId"
                        element={<MenuItemDetails />}
                    />

                </Route>


                {/* ============================================
                    Restaurant Owner Routes
                    ============================================ */}

                <Route
                    element={
                        <ProtectedRoute
                            allowedRoles={["restaurant_owner"]}
                        />
                    }
                >

                    <Route
                        path="/owner/restaurants"
                        element={<OwnerDashboard />}
                    />

                    <Route
                        path="/owner/restaurants/new"
                        element={<CreateRestaurant />}
                    />

                    <Route
                        path="/owner/restaurants/:id"
                        element={<OwnerRestaurantDetails />}
                    />

                    <Route
                        path="/owner/restaurants/:id/orders"
                        element={<OwnerOrders />}
                    />

                    <Route
                        path="/owner/restaurants/:id/menu/edit"
                        element={<EditMenuItem />}
                    />

                    <Route
                        path="/owner/restaurants/:id/menu/add"
                        element={<AddMenuItem />}
                    />

                    {/* Legacy menu routes */}
                    <Route
                        path="/menu/edit"
                        element={<EditMenuItem />}
                    />

                    <Route
                        path="/menu/add"
                        element={<AddMenuItem />}
                    />

                </Route>

            </Routes>

        </BrowserRouter>
    );
}


export default App;
