
"""
Pydantic schemas for user authentication.

This module defines:
    - LoginRequest: Validates credentials submitted during login.
    - TokenResponse: Represents a successful authentication response.

These schemas establish the structure of requests and responses
used by the authentication API without performing authentication
or password verification themselves.
"""


from pydantic import BaseModel, ConfigDict, field_validator

from app.schemas.customer import normalize_email


# ============================================================
# Login Request
# ============================================================

class LoginRequest(BaseModel):
    """
    Validate credentials submitted to POST /auth/login.

    Credentials are supplied through the request body rather
    than the URL to avoid exposing passwords through URL logs
    or browser history.

    Additional fields are rejected to ensure that requests
    contain only the expected authentication credentials.
    """

    model_config = ConfigDict(extra="forbid")

    email: str
    password: str

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str) -> str:
        """
        Normalize and validate the supplied email address.

        Args:
            value: Email address supplied during login.

        Returns:
            The normalized email address.

        Raises:
            ValueError: If the email address has an invalid format.
        """

        # Use the same normalization rules as customer registration.
        return normalize_email(value)


# ============================================================
# Authentication Response
# ============================================================

class TokenResponse(BaseModel):
    """
    Represent the access token returned after a successful login.

    The client supplies this token in the Authorization header
    when making subsequent authenticated requests.

    The bearer token type identifies the authentication scheme
    used by the API.
    """

    access_token: str
    token_type: str = "bearer"
