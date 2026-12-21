from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from app.core.exceptions import NotFoundError
from app.dependencies import (
    get_current_user,
    get_user_db,
    require_admin,
    require_delivery_person,
)
from app.schemas.delivery import DeliveryRead
from app.schemas.delivery_person import (
    DeliveryPersonAvailabilityUpdate,
    DeliveryPersonCreate,
    DeliveryPersonRead,
)
from app.services.delivery_assignment_service import (
    create_delivery_person,
    list_delivery_persons,
    update_my_availability,
)
from app.services.delivery_service import list_my_deliveries

router = APIRouter()


@router.post("", response_model=DeliveryPersonRead, status_code=status.HTTP_201_CREATED)
def create_delivery_person_endpoint(
    payload: DeliveryPersonCreate,
    admin=Depends(require_admin),
    db: Client = Depends(get_user_db),
):
    try:
        return create_delivery_person(db=db, payload=payload)
    except Exception as exc:
        raise HTTPException(
            status_code=400, detail=f"Could not create delivery person: {exc}"
        ) from exc


@router.get("", response_model=list[DeliveryPersonRead])
def list_delivery_persons_endpoint(
    admin=Depends(require_admin),
    db: Client = Depends(get_user_db),
):
    return list_delivery_persons(db=db)


@router.patch("/me/availability", response_model=DeliveryPersonRead)
def update_my_availability_endpoint(
    payload: DeliveryPersonAvailabilityUpdate,
    person=Depends(require_delivery_person),
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return update_my_availability(
            db=db, user_id=str(user.id), is_available=payload.is_available
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/me/deliveries", response_model=list[DeliveryRead])
def get_my_deliveries_endpoint(
    person=Depends(require_delivery_person),
    db: Client = Depends(get_user_db),
):
    return list_my_deliveries(db=db, delivery_person_id=person["id"])
