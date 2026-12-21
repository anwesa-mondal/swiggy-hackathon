from datetime import datetime
from pydantic import BaseModel


class NotificationRead(BaseModel):
    id: str
    user_id: str
    delivery_id: str | None = None
    group_order_id: str | None = None
    title: str
    message: str
    type: str
    is_read: bool
    created_at: datetime | None = None
