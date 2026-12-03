
"""
Pydantic schemas for restaurant data.

This module defines:
    - Restaurant: Represents a complete restaurant record.
    - RestaurantCreate: Validates restaurant creation requests.
    - RestaurantUpdate: Validates partial restaurant updates.

Separate creation and update models prevent clients from
assigning protected properties such as restaurant identifiers,
owner identifiers, and ratings.

The complete restaurant model includes both client-supplied
information and properties managed by the backend.
"""


from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


# ============================================================
# Restaurant Response
# ============================================================

class Restaurant(BaseModel):
    """
    Represent a complete restaurant record.

    Fields:
        id: Unique identifier of the restaurant.
        owner_id: Identifier of the associated restaurant owner.
        name: Display name of the restaurant.
        cuisine: Type of cuisine served by the restaurant.
        rating: Current restaurant rating.
        address: Physical address of the restaurant.

    This model includes both restaurant information supplied
    by clients and properties managed by the backend.
    """

    id: int
    owner_id: str
    name: str
    cuisine: str
    rating: float
    address: str


# ============================================================
# Restaurant Creation
# ============================================================

class RestaurantCreate(BaseModel):
    """
    Validate information submitted when creating a restaurant.

    Required fields:
        name: Restaurant name, between 1 and 100 characters.
        cuisine: Cuisine type, between 1 and 100 characters.
        address: Restaurant address, between 1 and 200 characters.

    Restaurant identifiers, owner identifiers, and ratings
    are managed separately by the backend.

    Additional fields are rejected to prevent clients from
    assigning protected restaurant properties.
    """

    # Remove surrounding whitespace and reject fields
    # not explicitly defined by this model.
    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    name: str = Field(min_length=1, max_length=100)
    cuisine: str = Field(min_length=1, max_length=100)
    address: str = Field(min_length=1, max_length=200)


# ============================================================
# Restaurant Updates
# ============================================================

class RestaurantUpdate(BaseModel):
    """
    Validate partial updates to an existing restaurant.

    Only the restaurant's name, cuisine, and address may
    be modified through this model.

    Omitted fields remain unchanged, allowing PATCH requests
    to contain only the information being updated.

    Explicit null values are rejected to prevent required
    restaurant information from being removed.

    Protected properties, including restaurant identifiers,
    owner identifiers, and ratings, cannot be modified
    through this request model.
    """

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    # None defaults allow fields to be omitted from update
    # requests. Supplied non-null values must still satisfy
    # the associated length restrictions.
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    cuisine: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    address: str | None = Field(
        default=None,
        min_length=1,
        max_length=200,
    )

    @model_validator(mode="before")
    @classmethod
    def reject_null_values(cls, data):
        """
        Reject explicitly supplied null restaurant values.

        Args:
            data: Raw request data before model validation.

        Returns:
            The original request data if no prohibited null
            values are present.

        Raises:
            ValueError: If a supplied name, cuisine, or
                address is null.

        Validation occurs before model construction so that
        omitted fields can be distinguished from fields
        explicitly assigned a null value.
        """

        if isinstance(data, dict):
            for field in ("name", "cuisine", "address"):

                # Allow omitted fields but reject explicit nulls.
                if field in data and data[field] is None:
                    raise ValueError(
                        f"{field} cannot be null"
                    )

        return data
