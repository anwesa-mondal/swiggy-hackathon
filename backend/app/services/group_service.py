from collections import defaultdict
from datetime import datetime, timezone

from supabase import Client

from app.config import settings
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.services.delivery_assignment_service import assign_delivery
from app.services.delivery_charge_service import calculate_and_allocate_charges
from app.services.parcel_service import create_parcels_for_group


def _require_group(db: Client, group_id: str) -> dict:
    response = (
        db.table("group_orders")
        .select("*")
        .eq("id", group_id)
        .maybe_single()
        .execute()
    )
    if response is None or response.data is None:
        raise NotFoundError("Group not found")
    return response.data


def _is_member(db: Client, group_id: str, student_id: str) -> bool:
    response = (
        db.table("group_members")
        .select("id")
        .eq("group_order_id", group_id)
        .eq("student_id", student_id)
        .maybe_single()
        .execute()
    )
    return response is not None and response.data is not None


def create_group(db: Client, payload, creator_id: str) -> dict:
    data = {
        "creator_id": creator_id,
        "restaurant_id": payload.restaurant_id,
        "delivery_gate": payload.delivery_gate,
        "deadline": payload.deadline.isoformat(),
        "status": "open",
    }
    response = db.table("group_orders").insert(data).execute()
    if not response.data:
        raise RuntimeError("Group insert returned no data")

    group = response.data[0]
    db.table("group_members").insert(
        {"group_order_id": group["id"], "student_id": creator_id}
    ).execute()
    return group


def list_open_groups(db: Client) -> list[dict]:
    response = (
        db.table("group_orders")
        .select("*")
        .eq("status", "open")
        .order("deadline")
        .execute()
    )
    return response.data or []


def get_group(db: Client, group_id: str, user_id: str) -> dict | None:
    response = (
        db.table("group_orders")
        .select("*")
        .eq("id", group_id)
        .maybe_single()
        .execute()
    )
    return response.data if response is not None else None


def join_group(db: Client, group_id: str, student_id: str) -> dict:
    group = _require_group(db, group_id)
    if group["status"] != "open":
        raise ValidationError("Group is no longer open for joining")

    existing = (
        db.table("group_members")
        .select("id, group_order_id, student_id")
        .eq("group_order_id", group_id)
        .eq("student_id", student_id)
        .maybe_single()
        .execute()
    )
    if existing is not None and existing.data is not None:
        return existing.data

    response = (
        db.table("group_members")
        .insert({"group_order_id": group_id, "student_id": student_id})
        .execute()
    )
    if not response.data:
        raise RuntimeError("Failed to join group")
    return response.data[0]


def get_group_summary(db: Client, group_id: str, user_id: str) -> dict:
    group = _require_group(db, group_id)
    if group["creator_id"] != user_id and not _is_member(db, group_id, user_id):
        raise ForbiddenError("Only group members can view the billing summary")

    restaurant_resp = (
        db.table("restaurants")
        .select("id, minimum_order")
        .eq("id", group["restaurant_id"])
        .maybe_single()
        .execute()
    )
    minimum_order = (
        float(restaurant_resp.data["minimum_order"])
        if restaurant_resp is not None and restaurant_resp.data is not None
        else 0.0
    )

    cart_resp = (
        db.table("cart_items")
        .select("student_id, menu_item_id, quantity")
        .eq("group_order_id", group_id)
        .execute()
    )
    cart_items = cart_resp.data or []

    menu_resp = (
        db.table("menu_items")
        .select("id, price")
        .eq("restaurant_id", group["restaurant_id"])
        .execute()
    )
    prices = {row["id"]: float(row["price"]) for row in (menu_resp.data or [])}

    per_student: dict[str, float] = defaultdict(float)
    for item in cart_items:
        unit_price = prices.get(item["menu_item_id"], 0.0)
        per_student[item["student_id"]] += unit_price * int(item["quantity"])

    existing_contrib_resp = (
        db.table("contributions")
        .select("student_id, payment_status")
        .eq("group_order_id", group_id)
        .execute()
    )
    existing_status = {
        row["student_id"]: row["payment_status"]
        for row in (existing_contrib_resp.data or [])
    }

    is_timed = bool(group.get("timed"))
    contributions = []
    for student_id, amount in sorted(per_student.items()):
        rounded = round(amount, 2)
        payment_status = existing_status.get(student_id, "pending")
        if not is_timed:
            db.table("contributions").upsert(
                {
                    "group_order_id": group_id,
                    "student_id": student_id,
                    "amount": rounded,
                    "payment_status": payment_status,
                },
                on_conflict="group_order_id,student_id",
            ).execute()
        contributions.append(
            {
                "student_id": student_id,
                "amount": rounded,
                "payment_status": payment_status,
            }
        )

    total_amount = round(sum(c["amount"] for c in contributions), 2)
    return {
        "group_order_id": group_id,
        "status": group["status"],
        "restaurant_id": group["restaurant_id"],
        "minimum_order": minimum_order,
        "meets_minimum_order": total_amount >= minimum_order,
        "total_amount": total_amount,
        "contributions": contributions,
    }


def checkout_group(db: Client, group_id: str, user_id: str) -> dict:
    group = _require_group(db, group_id)
    if group.get("timed"):
        raise ValidationError("Checkout starts automatically at the deadline")
    if group["creator_id"] != user_id:
        raise ForbiddenError("Only the group creator can checkout the order")
    if group["status"] != "open":
        raise ValidationError(f"Cannot checkout group in '{group['status']}' status")

    summary = get_group_summary(db=db, group_id=group_id, user_id=user_id)
    if summary["total_amount"] <= 0:
        raise ValidationError("Cannot checkout an empty group cart")
    if not summary["meets_minimum_order"]:
        raise ValidationError(
            f"Order total {summary['total_amount']} is below minimum order {summary['minimum_order']}"
        )

    return fulfill_group(db, group_id, user_id, group, summary)


def fulfill_group(db, group_id, user_id, group, summary, frozen=None):
    rest_resp = (
        db.table("restaurants")
        .select("name, location")
        .eq("id", group["restaurant_id"])
        .maybe_single()
        .execute()
    )
    pickup_location = (
        f"{rest_resp.data['name']}, {rest_resp.data['location']}"
        if rest_resp is not None and rest_resp.data is not None
        else str(group["restaurant_id"])
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    existing_delivery_resp = (
        db.table("deliveries")
        .select("*")
        .eq("group_order_id", group_id)
        .maybe_single()
        .execute()
    )
    if existing_delivery_resp is not None and existing_delivery_resp.data is not None:
        delivery = existing_delivery_resp.data
    else:
        delivery_resp = (
            db.table("deliveries")
            .insert(
                {
                    "group_order_id": group_id,
                    "delivery_person_id": None,
                    "pickup_location": pickup_location,
                    "delivery_gate": group["delivery_gate"],
                    "status": "unassigned",
                    "delivery_fee": settings.DEFAULT_DELIVERY_FEE,
                    "created_at": now_iso,
                    "updated_at": now_iso,
                }
            )
            .execute()
        )
        if not delivery_resp.data:
            raise RuntimeError("Failed to create delivery record")
        delivery = delivery_resp.data[0]

        db.table("delivery_status_history").insert(
            {
                "delivery_id": delivery["id"],
                "previous_status": None,
                "new_status": "unassigned",
                "changed_by": user_id,
                "timestamp": now_iso,
                "notes": "Delivery created at group checkout",
            }
        ).execute()

    create_parcels_for_group(db=db, delivery_id=delivery["id"], group_order_id=group_id)

    if frozen:
        db.table("deliveries").update({"delivery_fee": float(frozen["fee"])}).eq("id", delivery["id"]).execute()
        db.table("delivery_charges").insert({
            "delivery_id": delivery["id"], "group_order_id": group_id,
            "total_delivery_fee": float(frozen["fee"]), "allocation_method": frozen["allocation"],
        }).execute()
    else:
        charges = calculate_and_allocate_charges(
            db=db,
            delivery_id=delivery["id"],
            total_delivery_fee=settings.DEFAULT_DELIVERY_FEE,
            allocation_method=settings.DEFAULT_DELIVERY_ALLOCATION_METHOD,
        )

    assigned_delivery = assign_delivery(
        db=db,
        delivery_id=delivery["id"],
        actor_user_id=user_id,
        is_auto=True,
    )

    db.table("group_orders").update({"status": "ordered"}).eq("id", group_id).execute()

    if frozen:
        return
    updated_contributions = [
        {
            "student_id": row["student_id"],
            "amount": row["total_contribution"],
            "payment_status": "pending",
        }
        for row in charges["breakdown"]
    ]
    summary["status"] = "ordered"
    summary["contributions"] = updated_contributions
    summary["total_amount"] = round(
        sum(c["amount"] for c in updated_contributions), 2
    )
    summary["delivery_id"] = assigned_delivery["id"]
    summary["delivery_status"] = assigned_delivery["status"]
    return summary
