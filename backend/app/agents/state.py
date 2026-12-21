from typing import TypedDict


class RecommendationState(TypedDict, total=False):
    restaurant_id: str
    request: str
    budget: float
    group_size: int
    preferences: list[str]
    menu_items: list[dict]
    recommendations: list[dict]
    explanation: str
