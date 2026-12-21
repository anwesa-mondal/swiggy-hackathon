from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.core.security import is_admin_user
from app.dependencies import get_current_user, get_user_db
from app.schemas.delivery import DeliveryRead, GroupDeliveryChargesRead
from app.schemas.payment import CheckoutSummaryRead
from app.services.payment_service import get_checkout_summary
from app.schemas.group import (
    GroupCreate,
    GroupMemberRead,
    GroupRead,
    GroupSummaryRead,
)
from app.services.delivery_charge_service import get_group_charges
from app.services.delivery_service import get_group_delivery
from app.services.group_service import (
    checkout_group,
    create_group,
    get_group,
    get_group_summary,
    join_group,
    list_open_groups,
)

router = APIRouter()


@router.post("", response_model=GroupRead, status_code=status.HTTP_201_CREATED)
def create_group_endpoint(
    payload: GroupCreate,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return create_group(db=db, payload=payload, creator_id=str(user.id))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Could not create group") from exc


@router.get("", response_model=list[GroupRead])
def list_groups_endpoint(
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    return list_open_groups(db=db)


@router.get("/{group_id}", response_model=GroupRead)
def get_group_endpoint(
    group_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    result = get_group(db=db, group_id=group_id, user_id=str(user.id))
    if result is None:
        raise HTTPException(status_code=404, detail="Group not found")
    return result


@router.post("/{group_id}/join", response_model=GroupMemberRead)
def join_group_endpoint(
    group_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return join_group(db=db, group_id=group_id, student_id=str(user.id))
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{group_id}/summary", response_model=GroupSummaryRead)
def get_group_summary_endpoint(
    group_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return get_group_summary(db=db, group_id=group_id, user_id=str(user.id))
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/{group_id}/checkout", response_model=GroupSummaryRead)
def checkout_group_endpoint(
    group_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return checkout_group(db=db, group_id=group_id, user_id=str(user.id))
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{group_id}/delivery", response_model=DeliveryRead)
def get_group_delivery_endpoint(
    group_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return get_group_delivery(
            db=db,
            group_id=group_id,
            user_id=str(user.id),
            is_admin=is_admin_user(user),
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/{group_id}/charges", response_model=GroupDeliveryChargesRead)
def get_group_charges_endpoint(
    group_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return get_group_charges(
            db=db,
            group_id=group_id,
            user_id=str(user.id),
            is_admin=is_admin_user(user),
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/{group_id}/checkout-summary", response_model=CheckoutSummaryRead)
def get_group_checkout_summary_endpoint(
    group_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return get_checkout_summary(
            db=db,
            group_id=group_id,
            user_id=str(user.id),
            is_admin=is_admin_user(user),
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
