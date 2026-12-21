from supabase import Client

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError


def _require_open_group_member(db: Client, group_order_id: str, student_id: str) -> dict:
    group_resp = (
        db.table("group_orders")
        .select("id, restaurant_id, status")
        .eq("id", group_order_id)
        .maybe_single()
        .execute()
    )
    if group_resp is None or group_resp.data is None:
        raise NotFoundError("Group not found")
    group = group_resp.data
    if group["status"] != "open":
        raise ValidationError("Group is not open for cart changes")

    member_resp = (
        db.table("group_members")
        .select("id")
        .eq("group_order_id", group_order_id)
        .eq("student_id", student_id)
        .maybe_single()
        .execute()
    )
    if member_resp is None or member_resp.data is None:
        raise ForbiddenError("You must join the group before modifying its cart")
    return group


def add_cart_item(db: Client, payload, student_id: str) -> dict:
    group = _require_open_group_member(db, payload.group_order_id, student_id)

    menu_resp = (
        db.table("menu_items")
        .select("id, restaurant_id, available")
        .eq("id", payload.menu_item_id)
        .maybe_single()
        .execute()
    )
    if menu_resp is None or menu_resp.data is None:
        raise NotFoundError("Menu item not found")
    menu_item = menu_resp.data
    if menu_item["restaurant_id"] != group["restaurant_id"]:
        raise ValidationError("Menu item does not belong to the group's restaurant")
    if not menu_item["available"]:
        raise ValidationError("Menu item is currently unavailable")

    data = {
        "group_order_id": payload.group_order_id,
        "student_id": student_id,
        "menu_item_id": payload.menu_item_id,
        "quantity": payload.quantity,
    }
    response = db.table("cart_items").insert(data).execute()
    if not response.data:
        raise RuntimeError("Cart insert returned no data")
    return response.data[0]


def list_cart_items(db: Client, group_order_id: str, student_id: str) -> list[dict]:
    group_resp = (
        db.table("group_orders")
        .select("id")
        .eq("id", group_order_id)
        .maybe_single()
        .execute()
    )
    if group_resp is None or group_resp.data is None:
        raise NotFoundError("Group not found")

    member_resp = (
        db.table("group_members")
        .select("id")
        .eq("group_order_id", group_order_id)
        .eq("student_id", student_id)
        .maybe_single()
        .execute()
    )
    if member_resp is None or member_resp.data is None:
        raise ForbiddenError("Only group members can view the shared cart")

    response = (
        db.table("cart_items")
        .select("id, group_order_id, student_id, menu_item_id, quantity")
        .eq("group_order_id", group_order_id)
        .execute()
    )
    return response.data or []


def update_cart_item(db: Client, item_id: str, quantity: int, student_id: str) -> dict:
    item_resp = (
        db.table("cart_items")
        .select("id, group_order_id, student_id")
        .eq("id", item_id)
        .maybe_single()
        .execute()
    )
    if item_resp is None or item_resp.data is None:
        raise NotFoundError("Cart item not found")
    item = item_resp.data
    if item["student_id"] != student_id:
        raise ForbiddenError("You can only update your own cart items")

    _require_open_group_member(db, item["group_order_id"], student_id)

    response = (
        db.table("cart_items")
        .update({"quantity": quantity})
        .eq("id", item_id)
        .execute()
    )
    if not response.data:
        raise RuntimeError("Cart update returned no data")
    return response.data[0]


def delete_cart_item(db: Client, item_id: str, student_id: str) -> None:
    item_resp = (
        db.table("cart_items")
        .select("id, group_order_id, student_id")
        .eq("id", item_id)
        .maybe_single()
        .execute()
    )
    if item_resp is None or item_resp.data is None:
        raise NotFoundError("Cart item not found")
    item = item_resp.data
    if item["student_id"] != student_id:
        raise ForbiddenError("You can only delete your own cart items")

    _require_open_group_member(db, item["group_order_id"], student_id)
    db.table("cart_items").delete().eq("id", item_id).execute()
