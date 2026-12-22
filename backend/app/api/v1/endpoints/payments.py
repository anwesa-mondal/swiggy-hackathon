from fastapi import APIRouter, Depends, Header, HTTPException, Request
from supabase import Client

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.core.security import is_admin_user
from app.dependencies import get_current_user, get_user_db
from app.integrations.supabase import get_supabase
from app.schemas.payment import (
    CheckoutSummaryRead,
    PaymentRead,
    PaymentVerifyRequest,
    PaymentWebhookRequest,
)
from app.services.payment_service import (
    get_payment_detail,
    initiate_group_payments,
    process_payment_webhook,
    verify_payment,
)

router = APIRouter()


@router.post("/groups/{group_id}/initiate", response_model=CheckoutSummaryRead)
def initiate_group_payments_endpoint(
    group_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return initiate_group_payments(
            db=db,
            group_id=group_id,
            actor_user_id=str(user.id),
            is_admin=is_admin_user(user),
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/webhook", response_model=PaymentRead)
async def payment_webhook_endpoint(
    request: Request,
    x_gatepool_signature: str | None = Header(default=None),
    db: Client = Depends(get_supabase),
):
    raw_body = await request.body()
    try:
        payload = PaymentWebhookRequest.model_validate_json(raw_body)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid webhook payload") from exc

    try:
        return process_payment_webhook(
            db=db,
            raw_body=raw_body,
            signature=x_gatepool_signature,
            payload=payload,
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{payment_id}", response_model=PaymentRead)
def get_payment_endpoint(
    payment_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return get_payment_detail(
            db=db,
            payment_id=payment_id,
            user_id=str(user.id),
            is_admin=is_admin_user(user),
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/{payment_id}/verify", response_model=PaymentRead)
def verify_payment_endpoint(
    payment_id: str,
    payload: PaymentVerifyRequest | None = None,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return verify_payment(
            db=db,
            payment_id=payment_id,
            actor_user_id=str(user.id),
            provider_reference=payload.provider_reference if payload else None,
            is_admin=is_admin_user(user),
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
