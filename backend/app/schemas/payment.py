from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

PaymentStatus = Literal[
    "pending",
    "processing",
    "paid",
    "failed",
    "expired",
    "refunded",
]


class PaymentRead(BaseModel):
    id: str
    group_order_id: str
    student_id: str
    food_subtotal: Decimal
    delivery_charge: Decimal
    discount_amount: Decimal
    outstanding_dues: Decimal
    final_amount: Decimal
    payment_status: PaymentStatus
    payment_provider_reference: str | None = None
    payment_deadline: datetime
    created_at: datetime | None = None
    paid_at: datetime | None = None


class CheckoutSummaryRead(BaseModel):
    group_order_id: str
    group_status: str
    total_payable: Decimal
    paid_count: int
    pending_count: int
    expired_count: int
    confirmed_paid_student_ids: list[str]
    excluded_unpaid_student_ids: list[str]
    payments: list[PaymentRead]


class PaymentVerifyRequest(BaseModel):
    provider_reference: str | None = Field(default=None, max_length=128)


class PaymentWebhookRequest(BaseModel):
    payment_id: str
    provider_reference: str = Field(min_length=1, max_length=128)
    status: Literal["paid", "failed"]
    idempotency_key: str | None = Field(default=None, max_length=128)


class OutstandingDueRead(BaseModel):
    id: str
    student_id: str
    source_group_order_id: str | None = None
    amount: Decimal
    reason: str | None = None
    status: Literal["outstanding", "settled", "waived"]
    settled_payment_id: str | None = None
    created_at: datetime | None = None
    settled_at: datetime | None = None


class PaymentTransactionRead(BaseModel):
    id: str
    payment_id: str
    student_id: str
    event_type: str
    status: str
    amount: Decimal
    provider_reference: str | None = None
    idempotency_key: str | None = None
    created_at: datetime | None = None
