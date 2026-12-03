
"""
Pydantic schemas and validation utilities for customer accounts.

This module defines:
    - Customer: Represents account information returned by the API.
    - CustomerCreate: Validates customer registration requests.
    - CustomerUpdate: Validates partial profile updates.

The module also provides shared email normalization used during
both registration and authentication.

Clients cannot assign their own account identifiers, roles,
or activation status through registration or profile updates.
Password hashes are excluded from account response models.
"""


import re

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


# ============================================================
# Email Normalization and Validation
# ============================================================

# Require a basic email address structure containing a local
# part, an @ symbol, and a domain without whitespace.
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(value: str) -> str:
    """
    Normalize an email address and validate its basic format.

    Args:
        value: The email address supplied by the client.

    Returns:
        A lowercase email address without surrounding whitespace.

    Raises:
        ValueError: If the email address has an invalid format.

    Normalization ensures that differences in capitalization
    or surrounding whitespace do not create separate account
    identities.
    """

    email = value.strip().lower()

    # Reject addresses that do not match the expected structure.
    if not _EMAIL_PATTERN.match(email):
        raise ValueError("Enter a valid email address")

    return email


# ============================================================
# Customer Response
# ============================================================

class Customer(BaseModel):
    """
    Represent a customer or staff account returned by the API.

    This model contains account identity, profile information,
    authorization role, and activation status.

    Passwords and password hashes are deliberately excluded
    to prevent exposure of authentication credentials through
    API responses.
    """

    id: str
    name: str
    email: str
    address: str | None = None
    role: str
    active: bool


# ============================================================
# Customer Registration
# ============================================================

class CustomerCreate(BaseModel):
    """
    Validate information submitted during customer registration.

    Names and passwords are required. An address may optionally
    be provided.

    Passwords must contain between 8 and 72 characters and
    must not exceed 72 bytes when encoded as UTF-8, ensuring
    compatibility with bcrypt.

    Additional fields are rejected to prevent clients from
    assigning protected account properties such as their ID,
    role, or activation status.
    """

    # Remove surrounding whitespace from string values and
    # reject fields not explicitly defined by this model.
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    name: str = Field(min_length=1, max_length=100)
    email: str
    password: str = Field(min_length=8, max_length=72)
    address: str | None = Field(default=None, min_length=1, max_length=200)

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str) -> str:
        """
        Normalize and validate the registration email address.

        Args:
            value: Email address supplied during registration.

        Returns:
            The normalized email address.

        Raises:
            ValueError: If the email address has an invalid format.
        """

        return normalize_email(value)

    @field_validator("password")
    @classmethod
    def check_password_bytes(cls, value: str) -> str:
        """
        Ensure that the password does not exceed bcrypt's byte limit.

        Args:
            value: Password supplied during registration.

        Returns:
            The password if its encoded length is valid.

        Raises:
            ValueError: If the password exceeds 72 UTF-8 bytes.

        Character length alone is insufficient because some
        Unicode characters require multiple bytes when encoded.
        """

        # Measure the encoded password rather than its character count.
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 bytes")

        return value


# ============================================================
# Customer Profile Updates
# ============================================================

class CustomerUpdate(BaseModel):
    """
    Validate partial updates to an existing customer profile.

    Only the customer's name and address may be modified
    through this model.

    Omitted fields remain unchanged, while explicitly supplied
    null values are rejected.

    Protected account properties, including email address,
    password, role, and activation status, cannot be modified
    through this request model.
    """

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    name: str | None = Field(default=None, min_length=1, max_length=100)
    address: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="before")
    @classmethod
    def reject_null_values(cls, data):
        """
        Reject explicitly supplied null profile values.

        Args:
            data: Raw request data before model validation.

        Returns:
            The original request data if no prohibited null
            values are present.

        Raises:
            ValueError: If a supplied name or address is null.

        Validation occurs before model construction so that
        omitted fields can be distinguished from fields
        explicitly assigned a null value.
        """

        if isinstance(data, dict):
            for field in ("name", "address"):

                # Allow omitted fields but reject explicit nulls.
                if field in data and data[field] is None:
                    raise ValueError(f"{field} cannot be null")

        return data
