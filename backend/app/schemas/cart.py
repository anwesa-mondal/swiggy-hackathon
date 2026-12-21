from pydantic import BaseModel, Field


class CartItemCreate(BaseModel):
    group_order_id: str
    menu_item_id: str
    quantity: int = Field(ge=1, le=20)


class CartItemUpdate(BaseModel):
    quantity: int = Field(ge=1, le=20)


class CartItemRead(BaseModel):
    id: str
    group_order_id: str
    student_id: str
    menu_item_id: str
    quantity: int
