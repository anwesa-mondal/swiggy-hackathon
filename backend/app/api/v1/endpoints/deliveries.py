from fastapi import APIRouter, Depends, HTTPException
from supabase import Client

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.core.security import is_admin_user
from app.dependencies import (
    get_current_user,
    get_user_db,
    require_admin,
    require_delivery_person,
)
from app.schemas.delivery import (
    DeliveryAssignRequest,
    DeliveryChargeCalculateRequest,
    DeliveryLocationCreate,
    DeliveryLocationRead,
    DeliveryRead,
    DeliveryRejectRequest,
    DeliveryStatusHistoryRead,
    DeliveryStatusUpdateRequest,
    GroupDeliveryChargesRead,
    ParcelCodeRegenerateResponse,
    ParcelRead,
    ParcelVerifyRequest,
)
from app.services.delivery_assignment_service import assign_delivery
from app.services.delivery_charge_service import calculate_and_allocate_charges
from app.services.delivery_service import (
    accept_delivery,
    get_delivery,
    get_delivery_history,
    get_latest_delivery_location,
    record_delivery_location,
    reject_delivery,
    transition_delivery_status,
)
from app.services.parcel_service import (
    list_delivery_parcels,
    regenerate_parcel_code,
    verify_parcel_otp,
)

router = APIRouter()


@router.post("/{delivery_id}/assign", response_model=DeliveryRead)
def assign_delivery_endpoint(
    delivery_id: str,
    payload: DeliveryAssignRequest,
    admin=Depends(require_admin),
    db: Client = Depends(get_user_db),
):
    try:
        return assign_delivery(
            db=db,
            delivery_id=delivery_id,
            actor_user_id=str(admin.id),
            delivery_person_id=payload.delivery_person_id,
            notes=payload.notes,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{delivery_id}", response_model=DeliveryRead)
def get_delivery_endpoint(
    delivery_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return get_delivery(
            db=db,
            delivery_id=delivery_id,
            user_id=str(user.id),
            is_admin=is_admin_user(user),
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/{delivery_id}/accept", response_model=DeliveryRead)
def accept_delivery_endpoint(
    delivery_id: str,
    person=Depends(require_delivery_person),
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return accept_delivery(db=db, delivery_id=delivery_id, actor_user_id=str(user.id))
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{delivery_id}/reject", response_model=DeliveryRead)
def reject_delivery_endpoint(
    delivery_id: str,
    payload: DeliveryRejectRequest | None = None,
    person=Depends(require_delivery_person),
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return reject_delivery(
            db=db,
            delivery_id=delivery_id,
            actor_user_id=str(user.id),
            notes=payload.notes if payload else None,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/{delivery_id}/status", response_model=DeliveryRead)
def update_delivery_status_endpoint(
    delivery_id: str,
    payload: DeliveryStatusUpdateRequest,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return transition_delivery_status(
            db=db,
            delivery_id=delivery_id,
            new_status=payload.status,
            actor_user_id=str(user.id),
            is_admin=is_admin_user(user),
            notes=payload.notes,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{delivery_id}/history", response_model=list[DeliveryStatusHistoryRead])
def get_delivery_history_endpoint(
    delivery_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return get_delivery_history(
            db=db,
            delivery_id=delivery_id,
            user_id=str(user.id),
            is_admin=is_admin_user(user),
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/{delivery_id}/location", response_model=DeliveryLocationRead)
def record_delivery_location_endpoint(
    delivery_id: str,
    payload: DeliveryLocationCreate,
    person=Depends(require_delivery_person),
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return record_delivery_location(
            db=db,
            delivery_id=delivery_id,
            actor_user_id=str(user.id),
            latitude=payload.latitude,
            longitude=payload.longitude,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{delivery_id}/location", response_model=DeliveryLocationRead)
def get_delivery_location_endpoint(
    delivery_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return get_latest_delivery_location(
            db=db,
            delivery_id=delivery_id,
            user_id=str(user.id),
            is_admin=is_admin_user(user),
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/{delivery_id}/parcels", response_model=list[ParcelRead])
def list_delivery_parcels_endpoint(
    delivery_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        delivery = get_delivery(
            db=db,
            delivery_id=delivery_id,
            user_id=str(user.id),
            is_admin=is_admin_user(user),
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    if not is_admin_user(user):
        # Students only see their own parcel; assigned delivery person sees all parcels
        is_driver = False
        delivery_person_id = delivery.get("delivery_person_id")
        if delivery_person_id:
            person_resp = (
                db.table("delivery_persons")
                .select("id, user_id")
                .eq("id", delivery_person_id)
                .maybe_single()
                .execute()
            )
            is_driver = bool(
                person_resp is not None
                and person_resp.data
                and str(person_resp.data.get("user_id")) == str(user.id)
            )
        parcels = list_delivery_parcels(db=db, delivery_id=delivery_id)
        if not is_driver:
            return [p for p in parcels if str(p["student_id"]) == str(user.id)]
        return parcels

    return list_delivery_parcels(db=db, delivery_id=delivery_id)


@router.post("/{delivery_id}/parcels/{parcel_id}/verify", response_model=ParcelRead)
def verify_parcel_endpoint(
    delivery_id: str,
    parcel_id: str,
    payload: ParcelVerifyRequest,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return verify_parcel_otp(
            db=db,
            delivery_id=delivery_id,
            parcel_id=parcel_id,
            code=payload.code,
            verifier_user_id=str(user.id),
            is_admin=is_admin_user(user),
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/{delivery_id}/parcels/{parcel_id}/regenerate-code",
    response_model=ParcelCodeRegenerateResponse,
)
def regenerate_parcel_code_endpoint(
    delivery_id: str,
    parcel_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return regenerate_parcel_code(
            db=db,
            delivery_id=delivery_id,
            parcel_id=parcel_id,
            actor_user_id=str(user.id),
            is_admin=is_admin_user(user),
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{delivery_id}/charges/calculate", response_model=GroupDeliveryChargesRead)
def calculate_delivery_charges_endpoint(
    delivery_id: str,
    payload: DeliveryChargeCalculateRequest,
    admin=Depends(require_admin),
    db: Client = Depends(get_user_db),
):
    try:
        return calculate_and_allocate_charges(
            db=db,
            delivery_id=delivery_id,
            total_delivery_fee=payload.total_delivery_fee,
            allocation_method=payload.allocation_method,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
