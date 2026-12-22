from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets

from supabase import Client

from app.config import settings
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.services.notification_service import (
    create_notification,
    get_group_participant_ids,
    notify_users,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _hash_otp(code: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.sha256(f"{salt}:{code}".encode("utf-8")).hexdigest()
    return f"{salt}:{digest}"


def _verify_otp_hash(code: str, stored_hash: str) -> bool:
    if ":" not in stored_hash:
        return False
    salt, expected_digest = stored_hash.split(":", 1)
    actual_digest = hashlib.sha256(f"{salt}:{code}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(actual_digest, expected_digest)


def _sanitize_parcel(parcel: dict) -> dict:
    return {
        "id": parcel["id"],
        "delivery_id": parcel["delivery_id"],
        "group_order_id": parcel["group_order_id"],
        "student_id": parcel["student_id"],
        "collection_status": parcel["collection_status"],
        "collected_at": parcel.get("collected_at"),
        "verified_by": parcel.get("verified_by"),
        "code_expires_at": parcel.get("code_expires_at"),
    }


def ensure_parcel_for_student(
    db: Client, delivery_id: str, group_order_id: str, student_id: str
) -> dict:
    """Create a parcel and private OTP for a single paid student if not already created."""
    existing = (
        db.table("delivery_parcels")
        .select("*")
        .eq("delivery_id", delivery_id)
        .eq("student_id", student_id)
        .maybe_single()
        .execute()
    )
    if existing is not None and existing.data is not None:
        return _sanitize_parcel(existing.data)

    expires_at = (_now() + timedelta(minutes=settings.PARCEL_OTP_TTL_MINUTES)).isoformat()
    otp = _generate_otp()
    code_hash = _hash_otp(otp)
    parcel_payload = {
        "delivery_id": delivery_id,
        "group_order_id": group_order_id,
        "student_id": student_id,
        "verification_code_hash": code_hash,
        "code_expires_at": expires_at,
        "failed_attempts": 0,
        "collection_status": "pending",
    }
    resp = (
        db.table("delivery_parcels")
        .upsert(
            parcel_payload,
            on_conflict="delivery_id,student_id",
            returning="minimal",
        )
        .execute()
    )
    create_notification(
        db=db,
        user_id=student_id,
        title="Your Parcel Collection Code",
        message=f"Present code {otp} at the delivery gate to collect your parcel.",
        notification_type="parcel_otp",
        delivery_id=delivery_id,
        group_order_id=group_order_id,
        dedupe_key=f"parcel_otp:{delivery_id}:{student_id}",
    )
    if resp is not None and resp.data:
        return _sanitize_parcel(resp.data[0])
    return _sanitize_parcel({"id": "", **parcel_payload})


def create_parcels_for_group(db: Client, delivery_id: str, group_order_id: str) -> list[dict]:
    cart_resp = (
        db.table("cart_items")
        .select("student_id")
        .eq("group_order_id", group_order_id)
        .execute()
    )
    student_ids = sorted({str(row["student_id"]) for row in (cart_resp.data or [])})
    expires_at = (_now() + timedelta(minutes=settings.PARCEL_OTP_TTL_MINUTES)).isoformat()

    created_parcels: list[dict] = []
    for student_id in student_ids:
        otp = _generate_otp()
        code_hash = _hash_otp(otp)
        parcel_payload = {
            "delivery_id": delivery_id,
            "group_order_id": group_order_id,
            "student_id": student_id,
            "verification_code_hash": code_hash,
            "code_expires_at": expires_at,
            "failed_attempts": 0,
            "collection_status": "pending",
        }
        resp = (
            db.table("delivery_parcels")
            .insert(
                parcel_payload,
                returning="minimal",
            )
            .execute()
        )
        if resp is not None and resp.data:
            created_parcels.append(_sanitize_parcel(resp.data[0]))
        else:
            created_parcels.append(_sanitize_parcel({"id": "", **parcel_payload}))

        create_notification(
            db=db,
            user_id=student_id,
            title="Your Parcel Collection Code",
            message=f"Present code {otp} at the delivery gate to collect your parcel.",
            notification_type="parcel_otp",
            delivery_id=delivery_id,
            group_order_id=group_order_id,
            dedupe_key=f"parcel_otp:{delivery_id}:{student_id}",
        )

    return created_parcels


def list_delivery_parcels(db: Client, delivery_id: str) -> list[dict]:
    response = (
        db.table("delivery_parcels")
        .select("*")
        .eq("delivery_id", delivery_id)
        .execute()
    )
    return [_sanitize_parcel(row) for row in (response.data or [])]


def verify_parcel_otp(
    db: Client,
    delivery_id: str,
    parcel_id: str,
    code: str,
    verifier_user_id: str,
    is_admin: bool = False,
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

    if not is_admin:
        delivery_person_id = delivery.get("delivery_person_id")
        if not delivery_person_id:
            raise ForbiddenError("Only the assigned delivery person or admin can verify parcels")
        person_resp = (
            db.table("delivery_persons")
            .select("id, user_id")
            .eq("id", delivery_person_id)
            .maybe_single()
            .execute()
        )
        if person_resp is None or person_resp.data is None or str(person_resp.data.get("user_id")) != verifier_user_id:
            raise ForbiddenError("Only the assigned delivery person or admin can verify parcels")

    if delivery["status"] != "arrived_at_gate":
        raise ValidationError("Parcels can only be verified once the delivery has arrived at the gate")

    parcel_resp = (
        db.table("delivery_parcels")
        .select("*")
        .eq("id", parcel_id)
        .eq("delivery_id", delivery_id)
        .maybe_single()
        .execute()
    )
    if parcel_resp is None or parcel_resp.data is None:
        raise NotFoundError("Parcel not found")
    parcel = parcel_resp.data

    if parcel["collection_status"] == "collected":
        raise ValidationError("Parcel has already been collected")

    expires_raw = parcel.get("code_expires_at")
    if expires_raw:
        expires_dt = datetime.fromisoformat(str(expires_raw).replace("Z", "+00:00"))
        if _now() > expires_dt:
            raise ValidationError("Collection code has expired; please regenerate a new code")

    attempts = int(parcel.get("failed_attempts", 0))
    if attempts >= settings.PARCEL_OTP_MAX_ATTEMPTS:
        raise ValidationError("Maximum verification attempts exceeded; regenerate code")

    if not _verify_otp_hash(code.strip(), parcel["verification_code_hash"]):
        db.table("delivery_parcels").update({"failed_attempts": attempts + 1}).eq(
            "id", parcel_id
        ).execute()
        raise ValidationError("Invalid collection code")

    now_iso = _now().isoformat()
    updated_resp = (
        db.table("delivery_parcels")
        .update(
            {
                "collection_status": "collected",
                "collected_at": now_iso,
                "verified_by": verifier_user_id,
            }
        )
        .eq("id", parcel_id)
        .execute()
    )
    if not updated_resp.data:
        raise RuntimeError("Failed to update parcel collection status")
    updated_parcel = _sanitize_parcel(updated_resp.data[0])

    create_notification(
        db=db,
        user_id=str(parcel["student_id"]),
        title="Parcel Collected",
        message="Your parcel has been verified and collected.",
        notification_type="parcel_collected",
        delivery_id=delivery_id,
        group_order_id=delivery["group_order_id"],
        dedupe_key=f"parcel_collected:{parcel_id}",
    )

    # Auto-complete delivery when all parcels are collected
    all_parcels_resp = (
        db.table("delivery_parcels")
        .select("id, collection_status")
        .eq("delivery_id", delivery_id)
        .execute()
    )
    all_parcels = all_parcels_resp.data or []
    if all_parcels and all(p["collection_status"] == "collected" for p in all_parcels):
        db.table("deliveries").update(
            {"status": "completed", "completed_at": now_iso, "updated_at": now_iso}
        ).eq("id", delivery_id).execute()

        db.table("group_orders").update({"status": "delivered"}).eq(
            "id", delivery["group_order_id"]
        ).execute()

        db.table("delivery_status_history").insert(
            {
                "delivery_id": delivery_id,
                "previous_status": delivery["status"],
                "new_status": "completed",
                "changed_by": verifier_user_id,
                "timestamp": now_iso,
                "notes": "All student parcels collected",
            }
        ).execute()

        participants = get_group_participant_ids(db, delivery["group_order_id"])
        notify_users(
            db=db,
            user_ids=participants,
            title="Delivery Completed",
            message="All group order parcels have been collected at the gate.",
            notification_type="delivery_completed",
            delivery_id=delivery_id,
            group_order_id=delivery["group_order_id"],
            dedupe_prefix=f"delivery_completed:{delivery_id}",
        )

    return updated_parcel


def regenerate_parcel_code(
    db: Client,
    delivery_id: str,
    parcel_id: str,
    actor_user_id: str,
    is_admin: bool = False,
) -> dict:
    parcel_resp = (
        db.table("delivery_parcels")
        .select("*")
        .eq("id", parcel_id)
        .eq("delivery_id", delivery_id)
        .maybe_single()
        .execute()
    )
    if parcel_resp is None or parcel_resp.data is None:
        raise NotFoundError("Parcel not found")
    parcel = parcel_resp.data

    if not is_admin and str(parcel["student_id"]) != actor_user_id:
        raise ForbiddenError("You can only regenerate your own parcel collection code")

    if parcel["collection_status"] == "collected":
        raise ValidationError("Parcel has already been collected")

    otp = _generate_otp()
    expires_at = _now() + timedelta(minutes=settings.PARCEL_OTP_TTL_MINUTES)
    expires_iso = expires_at.isoformat()

    db.table("delivery_parcels").update(
        {
            "verification_code_hash": _hash_otp(otp),
            "code_expires_at": expires_iso,
            "failed_attempts": 0,
        }
    ).eq("id", parcel_id).execute()

    create_notification(
        db=db,
        user_id=str(parcel["student_id"]),
        title="New Parcel Collection Code",
        message=f"Your new collection code is {otp}.",
        notification_type="parcel_otp",
        delivery_id=delivery_id,
        group_order_id=parcel["group_order_id"],
    )

    return {
        "parcel_id": parcel_id,
        "delivery_id": delivery_id,
        "student_id": str(parcel["student_id"]),
        "code_expires_at": expires_at,
        "message": "A new collection code has been sent to your notifications.",
    }
