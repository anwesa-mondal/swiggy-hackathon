from fastapi import APIRouter, Depends, HTTPException, status
from supabase import Client

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.dependencies import get_current_user, get_user_db
from app.schemas.cart import CartItemCreate, CartItemRead, CartItemUpdate
from app.services.cart_service import (
    add_cart_item,
    delete_cart_item,
    list_cart_items,
    update_cart_item,
)

router = APIRouter()


@router.post("/items", response_model=CartItemRead, status_code=status.HTTP_201_CREATED)
def add_cart_item_endpoint(
    payload: CartItemCreate,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return add_cart_item(db=db, payload=payload, student_id=str(user.id))
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{group_order_id}", response_model=list[CartItemRead])
def list_cart_items_endpoint(
    group_order_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return list_cart_items(
            db=db, group_order_id=group_order_id, student_id=str(user.id)
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.patch("/items/{item_id}", response_model=CartItemRead)
def update_cart_item_endpoint(
    item_id: str,
    payload: CartItemUpdate,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        return update_cart_item(
            db=db, item_id=item_id, quantity=payload.quantity, student_id=str(user.id)
        )
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_cart_item_endpoint(
    item_id: str,
    user=Depends(get_current_user),
    db: Client = Depends(get_user_db),
):
    try:
        delete_cart_item(db=db, item_id=item_id, student_id=str(user.id))
    except NotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ForbiddenError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
