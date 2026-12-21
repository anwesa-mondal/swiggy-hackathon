from pydantic import BaseModel


class GateRead(BaseModel):
    id: str
    college_id: str
    gate_name: str


class RestaurantRead(BaseModel):
    id: str
    name: str
    location: str
    minimum_order: float


class MenuItemRead(BaseModel):
    id: str
    restaurant_id: str
    name: str
    price: float
    available: bool
