from app.config import settings


def is_admin_user(user) -> bool:
    """Return True if the authenticated Supabase user has admin privileges."""
    app_meta = getattr(user, "app_metadata", None) or {}
    user_meta = getattr(user, "user_metadata", None) or {}
    if app_meta.get("role") == "admin" or user_meta.get("role") == "admin":
        return True

    admin_ids = {
        uid.strip() for uid in settings.ADMIN_USER_IDS.split(",") if uid.strip()
    }
    return str(getattr(user, "id", "")) in admin_ids
