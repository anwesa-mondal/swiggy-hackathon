from fastapi import APIRouter, Query

from app.schemas.catalogue import GateRead
from app.services.catalogue_service import list_gates

router = APIRouter()


@router.get("", response_model=list[GateRead])
def list_gates_endpoint(college_id: str | None = Query(default=None)):
    return list_gates(college_id=college_id)
