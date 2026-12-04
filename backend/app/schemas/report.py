from pydantic import BaseModel, Field


class RestaurantRevenue(BaseModel):
    restaurant_id: int 
    restaurant_name: str 
    revenue: float = Field(ge=0)

class RevenueReport(BaseModel):
    restaurants: list[RestaurantRevenue]


class MenuItemPopularity(BaseModel):
    item_id: str 
    item_name: str 
    restaurant_id: int
    quantity_ordered: int = Field(ge=0)

class MenuItemReport(BaseModel):
    items: list[MenuItemPopularity]

class OrderStatusCount(BaseModel):
    status: str
    count: int = Field(ge=0)

class OrderStatusReport(BaseModel):
    status_counts: list[OrderStatusCount]
