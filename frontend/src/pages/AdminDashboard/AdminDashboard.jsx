
/**
 * Administrator dashboard.
 *
 * This page provides:
 *     - Retrieval of the restaurant collection.
 *     - Administrator navigation to restaurant orders.
 *     - Access to staff delivery management functionality.
 *     - Loading, refresh, empty, and error states.
 *
 * Administrators may access restaurant orders across
 * the application rather than being restricted to
 * restaurants owned by their own account.
 *
 * Restaurant order and delivery authorization remain
 * the responsibility of the backend.
 */


import {
    useCallback,
    useEffect,
    useRef,
    useState,
} from "react";

import { Link } from "react-router-dom";

import { getRestaurants } from "../../api/restaurants";

import LogoutButton from
    "../../components/LogoutButton/LogoutButton";

// Reuse the existing restaurant dashboard styling
// to maintain visual consistency between staff roles.
import "../OwnerDashboard/OwnerDashboard.css";
import BusinessReports from "./BusinessReports";


// ============================================================
// Administrator Dashboard
// ============================================================

/**
 * Display restaurants available for administrative
 * order and delivery management.
 */
function AdminDashboard() {

    const [restaurants, setRestaurants] = useState([]);

    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");

    const requestId = useRef(0);


    // ========================================================
    // Restaurant Retrieval
    // ========================================================

    const loadRestaurants = useCallback(async () => {

        const currentRequest = ++requestId.current;

        setLoading(true);
        setError("");

        try {

            const data = await getRestaurants();

            if (
                currentRequest === requestId.current
            ) {
                setRestaurants(data);
            }

        } catch (err) {

            if (
                currentRequest === requestId.current
            ) {
                setError(err.message);
            }

        } finally {

            if (
                currentRequest === requestId.current
            ) {
                setLoading(false);
            }
        }

    }, []);


    // ========================================================
    // Initial Restaurant Loading
    // ========================================================

    useEffect(() => {

        loadRestaurants();

        return () => {

            // Ignore outstanding requests after the
            // administrator leaves the dashboard.
            requestId.current += 1;
        };

    }, [loadRestaurants]);


    // ========================================================
    // Administrator Dashboard Presentation
    // ========================================================

    return (
        <main className="owner-page">


            {/* Dashboard header */}
            <header className="owner-header">

                <div>

                    <LogoutButton />

                    <h1>Administrator Dashboard</h1>

                    <p>
                        Manage restaurant orders and deliveries.
                    </p>

                </div>

                <button
                    type="button"
                    className="owner-primary-button"
                    onClick={loadRestaurants}
                    disabled={loading}
                >
                    {loading
                        ? "Refreshing..."
                        : "Refresh restaurants"}
                </button>

            </header>


            {/* Restaurant collection heading */}
            <h2>Restaurants</h2>

            <p>
                Select a restaurant to manage its
                orders and associated deliveries.
            </p>


            {/* Loading state */}
            {loading && (
                <p role="status">
                    Loading restaurants...
                </p>
            )}


            {/* Retrieval error */}
            {error && (
                <p role="alert">
                    {error}
                </p>
            )}


            {/* Empty restaurant collection */}
            {!loading
                && !error
                && restaurants.length === 0 && (
                    <section className="owner-empty">

                        <h2>No restaurants available</h2>

                        <p>
                            Restaurants will appear here
                            once they have been registered.
                        </p>

                    </section>
                )}


            {/* Available restaurants */}
            {!loading
                && !error
                && restaurants.length > 0 && (
                    <div className="owner-grid">

                        {restaurants.map((restaurant) => (
                            <article
                                className="owner-card"
                                key={restaurant.id}
                            >

                                <h2>{restaurant.name}</h2>

                                <p>{restaurant.cuisine}</p>

                                <p>{restaurant.address}</p>

                                {restaurant.rating != null && (
                                    <p>
                                        Rating: {restaurant.rating}
                                    </p>
                                )}

                                <Link
                                    to={
                                        `/admin/restaurants/` +
                                        `${encodeURIComponent(restaurant.id)}` +
                                        `/orders`
                                    }
                                >
                                    Manage Orders and Deliveries →
                                </Link>

                            </article>
                        ))}

                    </div>
                )}

            <BusinessReports />
        </main>
    );
}


export default AdminDashboard;
