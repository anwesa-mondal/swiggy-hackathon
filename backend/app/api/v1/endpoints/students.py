from fastapi import APIRouter, Depends, HTTPException
from supabase import Client

from app.dependencies import get_current_user, get_user_db
from app.schemas.payment import OutstandingDueRead, PaymentRead
from app.schemas.student import StudentRead, StudentUpsert
from app.services.payment_service import (
    get_my_outstanding_dues,
    get_my_payment_history,
)
from app.services.student_service import get_student_profile, upsert_student_profile

router = APIRouter()


@router.get("/me", response_model=StudentRead)
def get_my_profile(
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    profile = get_student_profile(db=db, student_id=str(user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Student profile not found")
    return profile


@router.put("/me", response_model=StudentRead)
def upsert_my_profile(
    payload: StudentUpsert,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    return upsert_student_profile(db=db, student_id=str(user.id), payload=payload)


@router.get("/me/payment-history", response_model=list[PaymentRead])
def get_my_payment_history_endpoint(
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    return get_my_payment_history(db=db, student_id=str(user.id))


@router.get("/me/outstanding-dues", response_model=list[OutstandingDueRead])
def get_my_outstanding_dues_endpoint(
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    return get_my_outstanding_dues(db=db, student_id=str(user.id))
