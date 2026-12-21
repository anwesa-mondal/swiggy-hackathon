from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


DeliveryStatus = Literal[
    "unassigned",
    "assigned",
    "accepted",
    "rejected",
    "picked_up",
    "out_for_delivery",
    "arrived_at_gate",
    "completed",
    "cancelled",
    "failed",
]

AllocationMethod = Literal["equal", "proportional"]


class DeliveryAssignRequest(BaseModel):
    delivery_person_id: str | None = None
    notes: str | None = Field(default=None, max_length=300)


class DeliveryStatusUpdateRequest(BaseModel):
    status: DeliveryStatus
    notes: str | None = Field(default=None, max_length=300)


class DeliveryRejectRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=300)


class DeliveryRead(BaseModel):
    id: str
    group_order_id: str
    delivery_person_id: str | None = None
    pickup_location: str
    delivery_gate: str
    status: DeliveryStatus
    assigned_at: datetime | None = None
    picked_up_at: datetime | None = None
    arrived_at: datetime | None = None
    completed_at: datetime | None = None
    estimated_delivery_time: datetime | None = None
    delivery_fee: float
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DeliveryStatusHistoryRead(BaseModel):
    id: str
    delivery_id: str
    previous_status: str | None = None
    new_status: str
    changed_by: str | None = None
    timestamp: datetime | None = None
    notes: str | None = None


class DeliveryLocationCreate(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class DeliveryLocationRead(BaseModel):
    id: str | None = None
    delivery_id: str
    delivery_person_id: str
    latitude: float
    longitude: float
    recorded_at: datetime | None = None
    delivery_gate: str | None = None
    estimated_delivery_time: datetime | None = None


class ParcelRead(BaseModel):
    id: str
    delivery_id: str
    group_order_id: str
    student_id: str
    collection_status: Literal["pending", "collected"]
    collected_at: datetime | None = None
    verified_by: str | None = None
    code_expires_at: datetime | None = None


class ParcelVerifyRequest(BaseModel):
    code: str = Field(min_length=4, max_length=12)


class ParcelCodeRegenerateResponse(BaseModel):
    parcel_id: str
    delivery_id: str
    student_id: str
    code_expires_at: datetime
    message: str


class DeliveryChargeCalculateRequest(BaseModel):
    total_delivery_fee: float = Field(ge=0)
    allocation_method: AllocationMethod = "proportional"


class StudentDeliveryChargeRead(BaseModel):
    student_id: str
    food_subtotal: float
    delivery_fee_share: float
    total_contribution: float


class GroupDeliveryChargesRead(BaseModel):
    delivery_id: str
    group_order_id: str
    total_delivery_fee: float
    allocation_method: AllocationMethod
    breakdown: list[StudentDeliveryChargeRead]
