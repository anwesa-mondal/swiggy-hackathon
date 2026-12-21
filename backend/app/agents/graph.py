from langgraph.graph import END, START, StateGraph

from app.agents.nodes import (
    format_result,
    parse_request,
    rank_options,
    retrieve_menu,
)
from app.agents.state import RecommendationState


def build_recommendation_graph():
    builder = StateGraph(RecommendationState)
    builder.add_node("parse_request", parse_request)
    builder.add_node("retrieve_menu", retrieve_menu)
    builder.add_node("rank_options", rank_options)
    builder.add_node("format_result", format_result)

    builder.add_edge(START, "parse_request")
    builder.add_edge("parse_request", "retrieve_menu")
    builder.add_edge("retrieve_menu", "rank_options")
    builder.add_edge("rank_options", "format_result")
    builder.add_edge("format_result", END)
    return builder.compile()


recommendation_graph = build_recommendation_graph()


async def run_recommendation(
    restaurant_id: str,
    request: str,
    budget: float | None = None,
    group_size: int | None = None,
    preferences: list[str] | None = None,
) -> RecommendationState:
    initial_state: RecommendationState = {
        "restaurant_id": restaurant_id,
        "request": request,
    }
    if budget is not None:
        initial_state["budget"] = budget
    if group_size is not None:
        initial_state["group_size"] = group_size
    if preferences:
        initial_state["preferences"] = preferences

    return await recommendation_graph.ainvoke(initial_state)
