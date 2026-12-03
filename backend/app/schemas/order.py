from pydantic import BaseModel, Field


class OrderItem(BaseModel):
    item_id: str
    name: str
    description: str
    quantity: int = Field(gt=0)
    unit_price: float = Field(ge=0)
    total_price: float = Field(ge=0)


class CustomerSnapshot(BaseModel):
    name: str
    address: str | None = None


class RestaurantSnapshot(BaseModel):
    name: str
    address: str | None = None


class Order(BaseModel):
    id: str
    customer_id: str
    restaurant_id: int
    items: list[OrderItem]
    subtotal: float
    total: float
    status: str = "placed"
    customer_snapshot: CustomerSnapshot | None = None
    restaurant_snapshot: RestaurantSnapshot | None = None