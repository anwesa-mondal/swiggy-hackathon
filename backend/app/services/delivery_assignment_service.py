from datetime import datetime, timezone
import threading

from supabase import Client

from app.config import settings
from app.core.exceptions import NotFoundError, ValidationError
from app.services.notification_service import (
    create_notification,
    get_group_participant_ids,
    notify_users,
)

ACTIVE_DELIVERY_STATUSES = {
    "assigned",
    "accepted",
    "picked_up",
    "out_for_delivery",
    "arrived_at_gate",
}

_assignment_lock = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_delivery_person(db: Client, payload) -> dict:
    data = {
        "user_id": payload.user_id,
        "name": payload.name,
        "phone": payload.phone,
        "college_id": payload.college_id,
        "is_available": payload.is_available,
        "is_active": payload.is_active,
    }
    response = db.table("delivery_persons").insert(data).execute()
    if not response.data:
        raise RuntimeError("Delivery person insert returned no data")
    return response.data[0]


def list_delivery_persons(db: Client) -> list[dict]:
    response = db.table("delivery_persons").select("*").order("name").execute()
    return response.data or []


def update_my_availability(db: Client, user_id: str, is_available: bool) -> dict:
    person_resp = (
        db.table("delivery_persons")
        .select("*")
        .eq("user_id", user_id)
        .maybe_single()
        .execute()
    )
    if person_resp is None or person_resp.data is None:
        raise NotFoundError("Delivery person profile not found")

    person = person_resp.data
    response = (
        db.table("delivery_persons")
        .update({"is_available": is_available})
        .eq("id", person["id"])
        .execute()
    )
    if not response.data:
        raise RuntimeError("Failed to update availability")
    return response.data[0]


def _active_workload_count(db: Client, delivery_person_id: str) -> int:
    response = (
        db.table("deliveries")
        .select("id, status")
        .eq("delivery_person_id", delivery_person_id)
        .execute()
    )
    return sum(
        1
        for row in (response.data or [])
        if row.get("status") in ACTIVE_DELIVERY_STATUSES
    )


def find_eligible_delivery_person(db: Client) -> dict | None:
    response = (
        db.table("delivery_persons")
        .select("*")
        .eq("is_active", True)
        .eq("is_available", True)
        .execute()
    )
    candidates = response.data or []
    best_person: dict | None = None
    best_load: int | None = None

    for person in candidates:
        load = _active_workload_count(db, person["id"])
        if load >= settings.DELIVERY_MAX_ACTIVE_ASSIGNMENTS:
            continue
        if best_load is None or load < best_load:
            best_person = person
            best_load = load

    return best_person


def assign_delivery(
    db: Client,
    delivery_id: str,
    actor_user_id: str,
    delivery_person_id: str | None = None,
    notes: str | None = None,
    is_auto: bool = False,
) -> dict:
    with _assignment_lock:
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
        previous_status = delivery["status"]
        if previous_status not in {"unassigned", "rejected", "assigned"}:
            raise ValidationError(
                f"Cannot assign delivery in '{previous_status}' status"
            )

        if delivery_person_id is not None:
            person_resp = (
                db.table("delivery_persons")
                .select("*")
                .eq("id", delivery_person_id)
                .maybe_single()
                .execute()
            )
            if person_resp is None or person_resp.data is None:
                raise NotFoundError("Delivery person not found")
            person = person_resp.data
            if not person.get("is_active") or not person.get("is_available"):
                raise ValidationError("Delivery person is inactive or unavailable")
            if _active_workload_count(db, person["id"]) >= settings.DELIVERY_MAX_ACTIVE_ASSIGNMENTS:
                raise ValidationError("Delivery person has reached active workload limit")
        else:
            person = find_eligible_delivery_person(db)
            if person is None:
                if is_auto:
                    return delivery
                raise ValidationError("No eligible delivery person is currently available")

        now = _now_iso()
        updated_resp = (
            db.table("deliveries")
            .update(
                {
                    "delivery_person_id": person["id"],
                    "status": "assigned",
                    "assigned_at": now,
                    "updated_at": now,
                }
            )
            .eq("id", delivery_id)
            .execute()
        )
        if not updated_resp.data:
            raise RuntimeError("Failed to assign delivery")
        updated = updated_resp.data[0]

        is_reassignment = previous_status in {"rejected", "assigned"}
        db.table("delivery_status_history").insert(
            {
                "delivery_id": delivery_id,
                "previous_status": previous_status,
                "new_status": "assigned",
                "changed_by": actor_user_id,
                "timestamp": now,
                "notes": notes
                or (
                    f"Reassigned to {person['name']}"
                    if is_reassignment
                    else f"Assigned to {person['name']}"
                ),
            }
        ).execute()

    notif_type = "delivery_reassigned" if is_reassignment else "delivery_assigned"
    title = "Delivery Reassigned" if is_reassignment else "Delivery Assigned"
    group_msg = (
        f"{person['name']} has been assigned to deliver your group order to {updated['delivery_gate']}."
    )

    if person.get("user_id"):
        create_notification(
            db=db,
            user_id=str(person["user_id"]),
            title="New Delivery Assignment",
            message=f"Pickup from {updated['pickup_location']} and deliver to {updated['delivery_gate']}.",
            notification_type=notif_type,
            delivery_id=delivery_id,
            group_order_id=updated["group_order_id"],
            dedupe_key=f"{notif_type}:{delivery_id}:{person['id']}:{now}",
        )

    participants = get_group_participant_ids(db, updated["group_order_id"])
    notify_users(
        db=db,
        user_ids=participants,
        title=title,
        message=group_msg,
        notification_type=notif_type,
        delivery_id=delivery_id,
        group_order_id=updated["group_order_id"],
    )

    return updated
