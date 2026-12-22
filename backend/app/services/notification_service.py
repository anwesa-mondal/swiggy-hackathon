from supabase import Client

from app.config import settings
from app.core.exceptions import NotFoundError


def _dispatch_external_push_hook(notification: dict) -> None:
    """Extension point for future push providers (e.g. FCM) without touching delivery logic."""
    return None


def get_admin_user_ids() -> list[str]:
    return [uid.strip() for uid in settings.ADMIN_USER_IDS.split(",") if uid.strip()]


def get_group_participant_ids(db: Client, group_order_id: str) -> list[str]:
    user_ids: set[str] = set()
    group_resp = (
        db.table("group_orders")
        .select("creator_id")
        .eq("id", group_order_id)
        .maybe_single()
        .execute()
    )
    if group_resp is not None and group_resp.data and group_resp.data.get("creator_id"):
        user_ids.add(str(group_resp.data["creator_id"]))

    members_resp = (
        db.table("group_members")
        .select("student_id")
        .eq("group_order_id", group_order_id)
        .execute()
    )
    for row in members_resp.data or []:
        if row.get("student_id"):
            user_ids.add(str(row["student_id"]))

    return sorted(user_ids)


def create_notification(
    db: Client,
    user_id: str,
    title: str,
    message: str,
    notification_type: str,
    delivery_id: str | None = None,
    group_order_id: str | None = None,
    dedupe_key: str | None = None,
) -> dict | None:
    if dedupe_key:
        existing = (
            db.table("notifications")
            .select("*")
            .eq("dedupe_key", dedupe_key)
            .maybe_single()
            .execute()
        )
        if existing is not None and existing.data is not None:
            return existing.data

    payload = {
        "user_id": user_id,
        "delivery_id": delivery_id,
        "group_order_id": group_order_id,
        "title": title,
        "message": message,
        "type": notification_type,
        "is_read": False,
        "dedupe_key": dedupe_key,
    }
    response = db.table("notifications").insert(payload, returning="minimal").execute()
    created = dict(payload)
    if response is not None and response.data:
        created = response.data[0]
    _dispatch_external_push_hook(created)
    return created


def notify_users(
    db: Client,
    user_ids: list[str],
    title: str,
    message: str,
    notification_type: str,
    delivery_id: str | None = None,
    group_order_id: str | None = None,
    dedupe_prefix: str | None = None,
) -> list[dict]:
    created: list[dict] = []
    for uid in dict.fromkeys(user_ids):
        dedupe_key = f"{dedupe_prefix}:{uid}" if dedupe_prefix else None
        notif = create_notification(
            db=db,
            user_id=uid,
            title=title,
            message=message,
            notification_type=notification_type,
            delivery_id=delivery_id,
            group_order_id=group_order_id,
            dedupe_key=dedupe_key,
        )
        if notif is not None:
            created.append(notif)
    return created


def list_notifications(db: Client, user_id: str) -> list[dict]:
    response = (
        db.table("notifications")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return response.data or []


def mark_notification_read(db: Client, notification_id: str, user_id: str) -> dict:
    existing = (
        db.table("notifications")
        .select("*")
        .eq("id", notification_id)
        .eq("user_id", user_id)
        .maybe_single()
        .execute()
    )
    if existing is None or existing.data is None:
        raise NotFoundError("Notification not found")

    response = (
        db.table("notifications")
        .update({"is_read": True})
        .eq("id", notification_id)
        .eq("user_id", user_id)
        .execute()
    )
    if not response.data:
        raise RuntimeError("Failed to update notification")
    return response.data[0]
