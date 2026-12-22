
"""
Main entry point for the Food Delivery System backend.

This module is responsible for:
    - Initializing the FastAPI application.
    - Configuring Cross-Origin Resource Sharing (CORS).
    - Registering application API routers.
    - Registering shared exception handlers.

The application provides HTTP endpoints for authentication,
customer account management, restaurant management, menu
operations, shopping cart management, checkout, order
retrieval, delivery management, and reporting.

Run the backend from the backend/ directory using:

    python -m uvicorn app.main:app --reload

FastAPI automatically generates API documentation at:
    /docs:
        Interactive Swagger UI documentation.

    /redoc:
        Alternative API documentation.

    /openapi.json:
        Machine-readable OpenAPI specification.
"""


from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.auth import router as auth_router
from app.api.routes.cart import (
    cart_error_response,
    router as cart_router,
)
from app.api.routes.checkout import router as checkout_router
from app.api.routes.customers import router as customer_router
from app.api.routes.deliveries import (
    application_error_response,
    router as delivery_router,
)
from app.api.routes.health import router as health_router
from app.api.routes.menu import router as menu_router
from app.api.routes.orders import router as order_router
from app.api.routes.restaurants import router as restaurant_router
from app.core.exceptions import ApplicationError
from app.services.cart_service import CartError
from app.api.routes import report


# ============================================================
# FastAPI Application
# ============================================================

# Application metadata is included in FastAPI's automatically
# generated OpenAPI specification and interactive documentation.
app = FastAPI(
    title="Food Delivery System API",
    description=(
        "REST API for restaurant discovery and menu management. "
        "Supports restaurant browsing, filtering, creation, "
        "and editing, along with menu-item management. "
        "Customers register and log in to receive a bearer token; "
        "restaurant creation and editing require a restaurant owner."
    ),
    version="1.0.0",
)


# ============================================================
# Cross-Origin Resource Sharing (CORS)
# ============================================================

# During local development, the frontend and backend run
# on separate origins:
#
#     React/Vite frontend: http://localhost:5173
#     FastAPI backend:     http://localhost:8000
#
# Although both applications use localhost, their different
# port numbers cause browsers to treat them as separate origins.
#
# CORS middleware permits the configured frontend origin to
# communicate with the backend through browser-based requests.
#
# CORS is not an authentication or authorization mechanism.
# Protected endpoints must still verify the requesting user's
# identity and permissions independently.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",   # local Vite dev
        "http://localhost:8080",   # Docker frontend
        "http://127.0.0.1:8080",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================
# Application Exception Handlers
# ============================================================

# Translate cart service exceptions into appropriate HTTP
# responses through the shared cart exception handler.
#
# Registering the handler at the application level avoids
# duplicating exception-handling logic across cart endpoints.
app.add_exception_handler(CartError, cart_error_response)

# Translate application-level exceptions into appropriate
# HTTP responses through the shared application handler.
#
# Delivery services use these exceptions to communicate
# business-level failures without depending on FastAPI.
app.add_exception_handler(
    ApplicationError,
    application_error_response,
)


# ============================================================
# API Router Registration
# ============================================================

# Each router groups endpoints associated with a particular
# area of application functionality.
#
# Registering these routers makes their endpoints accessible
# through the main FastAPI application.


# Application availability and basic health monitoring.
app.include_router(health_router)

# Restaurant browsing, filtering, creation, and modification.
app.include_router(restaurant_router)

# Restaurant menu retrieval, creation, and modification.
app.include_router(menu_router)

# Individual order retrieval and customer order histories.
app.include_router(order_router)

# Delivery creation, assignment, and status management.
app.include_router(delivery_router)

# Shopping cart retrieval and item management.
app.include_router(cart_router)

# Customer registration and account management.
app.include_router(customer_router)

# User authentication and access token generation.
app.include_router(auth_router)

# Shopping cart validation, checkout, and order creation.
app.include_router(checkout_router)

# Report generation.
app.include_router(report.router)
