from fastapi import APIRouter, Depends, HTTPException

from app.agents.graph import run_recommendation
from app.dependencies import get_current_user
from app.schemas.recommendation import RecommendationRequest, RecommendationResponse
from app.services.catalogue_service import get_restaurant

router = APIRouter()


@router.post("", response_model=RecommendationResponse)
async def recommend_endpoint(
    payload: RecommendationRequest,
    user=Depends(get_current_user),
):
    restaurant = get_restaurant(payload.restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    result = await run_recommendation(
        restaurant_id=payload.restaurant_id,
        request=payload.request,
        budget=payload.budget,
        group_size=payload.group_size,
        preferences=payload.preferences,
    )
    return {
        "recommendations": result.get("recommendations", []),
        "explanation": result.get("explanation", ""),
    }
