from fastapi import APIRouter, Depends, HTTPException
from supabase import Client

from app.core.exceptions import NotFoundError
from app.dependencies import get_current_user, get_user_db
from app.schemas.notification import NotificationRead
from app.services.notification_service import list_notifications, mark_notification_read

router = APIRouter()


@router.get("", response_model=list[NotificationRead])
def list_my_notifications_endpoint(
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    return list_notifications(db=db, user_id=str(user.id))


@router.patch("/{notification_id}/read", response_model=NotificationRead)
def mark_notification_read_endpoint(
    notification_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return mark_notification_read(
            db=db, notification_id=notification_id, user_id=str(user.id)
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
