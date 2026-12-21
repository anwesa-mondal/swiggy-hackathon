from datetime import datetime
from pydantic import BaseModel, Field


class DeliveryPersonCreate(BaseModel):
    user_id: str | None = None
    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=6, max_length=20)
    college_id: str = Field(min_length=1, max_length=64)
    is_available: bool = True
    is_active: bool = True


class DeliveryPersonAvailabilityUpdate(BaseModel):
    is_available: bool


class DeliveryPersonRead(BaseModel):
    id: str
    user_id: str | None = None
    name: str
    phone: str
    college_id: str
    is_available: bool
    is_active: bool
    current_latitude: float | None = None
    current_longitude: float | None = None
    created_at: datetime | None = None
