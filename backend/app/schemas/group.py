from datetime import datetime
from pydantic import BaseModel, Field


class GroupCreate(BaseModel):
    restaurant_id: str
    delivery_gate: str = Field(min_length=2, max_length=100)
    deadline: datetime


class GroupRead(BaseModel):
    id: str
    creator_id: str
    restaurant_id: str
    delivery_gate: str
    deadline: datetime
    status: str


class GroupMemberRead(BaseModel):
    id: str
    group_order_id: str
    student_id: str


class StudentContributionRead(BaseModel):
    student_id: str
    amount: float
    payment_status: str


class GroupSummaryRead(BaseModel):
    group_order_id: str
    status: str
    restaurant_id: str
    minimum_order: float
    meets_minimum_order: bool
    total_amount: float
    contributions: list[StudentContributionRead]
    delivery_id: str | None = None
    delivery_status: str | None = None
