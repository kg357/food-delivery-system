
"""
FastAPI routes for application health monitoring.

This module provides a lightweight endpoint for verifying
that the backend application is running and responding
to HTTP requests.

Available endpoints:
    GET /health:
        Return the application's basic health status.

The health endpoint is publicly accessible and does not
require authentication.

Unlike endpoints responsible for application data, this
endpoint does not depend on the service or repository layers.

A successful response confirms basic application availability
but does not establish the health of persistent storage or
other application components.
"""


from fastapi import APIRouter


# ============================================================
# Router Configuration
# ============================================================

router = APIRouter()


# ============================================================
# Application Health Check
# ============================================================

@router.get(
    "/health",
    summary="Check application health",
    description=(
        "Verify that the FastAPI application is running "
        "and responding to requests."
    ),
)
def health():
    """
    Return the application's basic health status.

    Returns:
        A dictionary containing the application's status.

    HTTP Responses:
        200: The application is running and responding
            to HTTP requests.

    FastAPI automatically serializes the returned dictionary
    into a JSON response.

    This endpoint may be used by development tools,
    deployment services, or monitoring systems to check
    basic backend availability.

    It does not verify the existence, accessibility, or
    integrity of persistent JSON storage.
    """

    return {
        "status": "OK"
    }
