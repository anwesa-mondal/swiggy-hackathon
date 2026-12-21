from pydantic import BaseModel, Field


class RecommendationRequest(BaseModel):
    restaurant_id: str
    request: str = Field(min_length=2, max_length=500)
    budget: float | None = Field(default=None, gt=0)
    group_size: int | None = Field(default=None, ge=1, le=50)
    preferences: list[str] = Field(default_factory=list)


class RecommendationResponse(BaseModel):
    recommendations: list[dict]
    explanation: str
