import { getSession } from "../auth/session";

const API_BASE = "http://localhost:8000";

async function reportRequest(path) {
    const session = getSession();

    if (!session || session.role !== "admin") {
        throw new Error("You must be signed in as an administrator.");
    }

    const response = await fetch(`${API_BASE}${path}`, {
        method: "GET",
        headers: {
            Authorization: `Bearer ${session.token}`,
        },
        cache: "no-store",
    });

    const data = await response.json().catch(() => null);

    if (!response.ok) {
        throw new Error(
            data?.detail || `Report request failed (${response.status})`
        );
    }

    return data;
}

export async function getRevenueReport() {
    return reportRequest("/reports/revenue");
}

export async function getMenuItemReport() {
    return reportRequest("/reports/menu-items");
}

export async function getOrderStatusReport() {
    return reportRequest("/reports/orders");
}