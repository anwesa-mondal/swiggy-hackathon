from datetime import datetime, timezone

from supabase import Client

from app.config import settings
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.services.delivery_assignment_service import ACTIVE_DELIVERY_STATUSES
from app.services.notification_service import (
    get_admin_user_ids,
    get_group_participant_ids,
    notify_users,
)

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "unassigned": {"assigned", "cancelled"},
    "assigned": {"accepted", "rejected", "cancelled"},
    "rejected": {"assigned", "cancelled"},
    "accepted": {"picked_up", "cancelled", "failed"},
    "picked_up": {"out_for_delivery", "cancelled", "failed"},
    "out_for_delivery": {"arrived_at_gate", "cancelled", "failed"},
    "arrived_at_gate": {"completed", "cancelled", "failed"},
    "completed": set(),
    "cancelled": set(),
    "failed": set(),
}

DELIVERY_PERSON_TARGET_STATUSES = {
    "accepted",
    "rejected",
    "picked_up",
    "out_for_delivery",
    "arrived_at_gate",
}

ADMIN_ONLY_TARGET_STATUSES = {"cancelled", "failed", "completed"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _is_group_participant(db: Client, group_order_id: str, user_id: str) -> bool:
    group_resp = (
        db.table("group_orders")
        .select("creator_id")
        .eq("id", group_order_id)
        .maybe_single()
        .execute()
    )
    if group_resp is not None and group_resp.data and str(group_resp.data.get("creator_id")) == user_id:
        return True
    member_resp = (
        db.table("group_members")
        .select("id")
        .eq("group_order_id", group_order_id)
        .eq("student_id", user_id)
        .maybe_single()
        .execute()
    )
    return member_resp is not None and member_resp.data is not None


def _get_assigned_person(db: Client, delivery: dict) -> dict | None:
    person_id = delivery.get("delivery_person_id")
    if not person_id:
        return None
    resp = (
        db.table("delivery_persons")
        .select("*")
        .eq("id", person_id)
        .maybe_single()
        .execute()
    )
    return resp.data if resp is not None else None


def _require_delivery_view_access(
    db: Client, delivery: dict, user_id: str, is_admin: bool = False
) -> None:
    if is_admin:
        return
    if _is_group_participant(db, delivery["group_order_id"], user_id):
        return
    person = _get_assigned_person(db, delivery)
    if person and str(person.get("user_id")) == user_id:
        return
    raise ForbiddenError("You are not authorized to access this delivery")


def get_delivery(
    db: Client, delivery_id: str, user_id: str, is_admin: bool = False
) -> dict:
    resp = (
        db.table("deliveries")
        .select("*")
        .eq("id", delivery_id)
        .maybe_single()
        .execute()
    )
    if resp is None or resp.data is None:
        raise NotFoundError("Delivery not found")
    _require_delivery_view_access(db, resp.data, user_id, is_admin=is_admin)
    return resp.data if resp is not None else None


def get_group_delivery(
    db: Client, group_id: str, user_id: str, is_admin: bool = False
) -> dict:
    resp = (
        db.table("deliveries")
        .select("*")
        .eq("group_order_id", group_id)
        .maybe_single()
        .execute()
    )
    if resp is None or resp.data is None:
        raise NotFoundError("Delivery not found for this group")
    _require_delivery_view_access(db, resp.data, user_id, is_admin=is_admin)
    return resp.data if resp is not None else None


def list_my_deliveries(db: Client, delivery_person_id: str) -> list[dict]:
    resp = (
        db.table("deliveries")
        .select("*")
        .eq("delivery_person_id", delivery_person_id)
        .order("created_at", desc=True)
        .execute()
    )
    return resp.data if resp is not None else None or []


def get_delivery_history(
    db: Client, delivery_id: str, user_id: str, is_admin: bool = False
) -> list[dict]:
    get_delivery(db, delivery_id, user_id, is_admin=is_admin)
    resp = (
        db.table("delivery_status_history")
        .select("*")
        .eq("delivery_id", delivery_id)
        .order("timestamp")
        .execute()
    )
    return resp.data if resp is not None else None or []


def transition_delivery_status(
    db: Client,
    delivery_id: str,
    new_status: str,
    actor_user_id: str,
    is_admin: bool = False,
    notes: str | None = None,
) -> dict:
    delivery_resp = (
        db.table("deliveries")
        .select("*")
        .eq("id", delivery_id)
        .maybe_single()
        .execute()
    )
    if delivery_resp is None or delivery_resp.data is None:
        raise NotFoundError("Delivery not found")
    delivery = delivery_resp.data

    current_status = delivery["status"]
    person = _get_assigned_person(db, delivery)
    is_assigned_driver = bool(person and str(person.get("user_id")) == actor_user_id)

    if new_status in DELIVERY_PERSON_TARGET_STATUSES:
        if not is_assigned_driver and not is_admin:
            raise ForbiddenError("Only the assigned delivery person can perform this update")
    elif new_status in ADMIN_ONLY_TARGET_STATUSES:
        if not is_admin:
            raise ForbiddenError("Only an administrator can perform this status transition")
    elif not is_admin:
        raise ForbiddenError("Unauthorized status transition")

    if new_status not in ALLOWED_TRANSITIONS.get(current_status, set()):
        raise ValidationError(
            f"Invalid status transition from '{current_status}' to '{new_status}'"
        )

    now_iso = _now().isoformat()
    updates: dict = {"status": new_status, "updated_at": now_iso}
    if new_status == "picked_up":
        updates["picked_up_at"] = now_iso
    elif new_status == "arrived_at_gate":
        updates["arrived_at"] = now_iso
    elif new_status == "completed":
        updates["completed_at"] = now_iso

    updated_resp = (
        db.table("deliveries").update(updates).eq("id", delivery_id).execute()
    )
    if not updated_resp.data:
        raise RuntimeError("Failed to update delivery status")
    updated = updated_resp.data[0]

    if new_status == "completed":
        db.table("group_orders").update({"status": "delivered"}).eq(
            "id", delivery["group_order_id"]
        ).execute()

    db.table("delivery_status_history").insert(
        {
            "delivery_id": delivery_id,
            "previous_status": current_status,
            "new_status": new_status,
            "changed_by": actor_user_id,
            "timestamp": now_iso,
            "notes": notes,
        }
    ).execute()

    _emit_status_notifications(db, updated, new_status)
    return updated


def _emit_status_notifications(db: Client, delivery: dict, new_status: str) -> None:
    group_id = delivery["group_order_id"]
    delivery_id = delivery["id"]
    participants = get_group_participant_ids(db, group_id)

    event_map = {
        "accepted": (
            participants,
            "Delivery Accepted",
            "A delivery partner accepted your group order.",
            "delivery_accepted",
        ),
        "rejected": (
            get_admin_user_ids(),
            "Delivery Rejected",
            f"Delivery {delivery_id} was rejected and needs reassignment.",
            "delivery_rejected",
        ),
        "picked_up": (
            participants,
            "Order Picked Up",
            f"Your group order has been picked up from {delivery['pickup_location']}.",
            "delivery_picked_up",
        ),
        "out_for_delivery": (
            participants,
            "Out for Delivery",
            f"Your order is on the way to {delivery['delivery_gate']}.",
            "delivery_out_for_delivery",
        ),
        "arrived_at_gate": (
            participants,
            "Arrived at Gate",
            f"Your delivery has arrived at {delivery['delivery_gate']}. Present your parcel code!",
            "delivery_arrived_at_gate",
        ),
        "completed": (
            participants,
            "Delivery Completed",
            "Your group order delivery is complete.",
            "delivery_completed",
        ),
        "failed": (
            participants + get_admin_user_ids(),
            "Delivery Failed",
            f"Delivery {delivery_id} failed. An administrator has been notified.",
            "delivery_failed",
        ),
    }

    if new_status in event_map:
        recipients, title, message, notif_type = event_map[new_status]
        notify_users(
            db=db,
            user_ids=recipients,
            title=title,
            message=message,
            notification_type=notif_type,
            delivery_id=delivery_id,
            group_order_id=group_id,
            dedupe_prefix=f"{notif_type}:{delivery_id}",
        )


def accept_delivery(db: Client, delivery_id: str, actor_user_id: str) -> dict:
    return transition_delivery_status(
        db=db,
        delivery_id=delivery_id,
        new_status="accepted",
        actor_user_id=actor_user_id,
        notes="Delivery accepted by assigned partner",
    )


def reject_delivery(
    db: Client, delivery_id: str, actor_user_id: str, notes: str | None = None
) -> dict:
    return transition_delivery_status(
        db=db,
        delivery_id=delivery_id,
        new_status="rejected",
        actor_user_id=actor_user_id,
        notes=notes or "Delivery rejected by assigned partner",
    )


def record_delivery_location(
    db: Client,
    delivery_id: str,
    actor_user_id: str,
    latitude: float,
    longitude: float,
) -> dict:
    delivery_resp = (
        db.table("deliveries")
        .select("*")
        .eq("id", delivery_id)
        .maybe_single()
        .execute()
    )
    if delivery_resp is None or delivery_resp.data is None:
        raise NotFoundError("Delivery not found")
    delivery = delivery_resp.data

    if delivery["status"] not in ACTIVE_DELIVERY_STATUSES:
        raise ValidationError("Location updates are only allowed for active deliveries")

    person = _get_assigned_person(db, delivery)
    if person is None or str(person.get("user_id")) != actor_user_id:
        raise ForbiddenError("Only the assigned delivery person can update location")

    latest_resp = (
        db.table("delivery_locations")
        .select("*")
        .eq("delivery_id", delivery_id)
        .order("recorded_at", desc=True)
        .execute()
    )
    latest_rows = latest_resp.data or []
    now = _now()
    if latest_rows and latest_rows[0].get("recorded_at"):
        last_dt = datetime.fromisoformat(
            str(latest_rows[0]["recorded_at"]).replace("Z", "+00:00")
        )
        elapsed = (now - last_dt).total_seconds()
        if elapsed < settings.LOCATION_UPDATE_MIN_INTERVAL_SECONDS:
            raise ValidationError("Location updates are rate-limited; please wait a few seconds")

    now_iso = now.isoformat()
    db.table("delivery_persons").update(
        {"current_latitude": latitude, "current_longitude": longitude}
    ).eq("id", person["id"]).execute()

    loc_resp = (
        db.table("delivery_locations")
        .insert(
            {
                "delivery_id": delivery_id,
                "delivery_person_id": person["id"],
                "latitude": latitude,
                "longitude": longitude,
                "recorded_at": now_iso,
            }
        )
        .execute()
    )
    if not loc_resp.data:
        raise RuntimeError("Failed to record delivery location")
    loc = loc_resp.data[0]
    loc["delivery_gate"] = delivery["delivery_gate"]
    loc["estimated_delivery_time"] = delivery.get("estimated_delivery_time")
    return loc


def get_latest_delivery_location(
    db: Client, delivery_id: str, user_id: str, is_admin: bool = False
) -> dict:
    delivery = get_delivery(db, delivery_id, user_id, is_admin=is_admin)
    resp = (
        db.table("delivery_locations")
        .select("*")
        .eq("delivery_id", delivery_id)
        .order("recorded_at", desc=True)
        .execute()
    )
    rows = resp.data or []
    if not rows:
        raise NotFoundError("No location recorded yet for this delivery")
    loc = dict(rows[0])
    loc["delivery_gate"] = delivery["delivery_gate"]
    loc["estimated_delivery_time"] = delivery.get("estimated_delivery_time")
    return loc
