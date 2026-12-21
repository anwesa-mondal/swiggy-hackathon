import json
import re

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.agents.prompts import FOOD_RECOMMENDATION_PROMPT
from app.agents.state import RecommendationState
from app.config import settings
from app.services.catalogue_service import list_menu_items


def _get_llm() -> ChatGoogleGenerativeAI | None:
    api_key = settings.GEMINI_API_KEY.strip()
    if not api_key or api_key == "YOUR_GEMINI_API_KEY":
        return None
    return ChatGoogleGenerativeAI(
        model=settings.GEMINI_MODEL,
        google_api_key=api_key,
        temperature=0.2,
    )


def _extract_json_block(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def parse_request(state: RecommendationState) -> RecommendationState:
    text = state.get("request", "")
    budget = state.get("budget")
    group_size = state.get("group_size")
    preferences = list(state.get("preferences") or [])

    if budget is None:
        budget_match = re.search(r"(?:rs\.?|inr|₹|budget\s*of?\s*)\s*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
        if budget_match:
            budget = float(budget_match.group(1))

    if group_size is None:
        group_match = re.search(r"(\d+)\s*(?:people|persons|students|friends)", text, re.IGNORECASE)
        group_size = int(group_match.group(1)) if group_match else 1

    if not preferences:
        for keyword in ("veg", "vegetarian", "chicken", "paneer", "spicy", "pizza", "biryani", "bowl"):
            if re.search(rf"\b{keyword}\b", text, re.IGNORECASE):
                preferences.append(keyword.lower())

    return {
        "budget": budget if budget is not None else 500.0,
        "group_size": max(1, int(group_size)),
        "preferences": preferences,
    }


async def retrieve_menu(state: RecommendationState) -> RecommendationState:
    if state.get("menu_items"):
        return {"menu_items": state["menu_items"]}

    restaurant_id = state.get("restaurant_id", "")
    if not restaurant_id:
        return {"menu_items": []}

    items = await list_menu_items(restaurant_id)
    return {"menu_items": items}


def _fallback_rank(
    available_items: list[dict], budget: float, preferences: list[str]
) -> tuple[list[dict], str]:
    def score(item: dict) -> tuple[int, float]:
        name_lower = item["name"].lower()
        pref_hits = sum(1 for p in preferences if p in name_lower)
        return (-pref_hits, float(item["price"]))

    sorted_items = sorted(available_items, key=score)
    selected: list[dict] = []
    running_total = 0.0

    for item in sorted_items:
        price = float(item["price"])
        if running_total + price <= budget:
            selected.append(
                {
                    "id": item["id"],
                    "name": item["name"],
                    "price": price,
                    "quantity": 1,
                }
            )
            running_total += price

    if not selected and sorted_items:
        cheapest = min(sorted_items, key=lambda x: float(x["price"]))
        selected.append(
            {
                "id": cheapest["id"],
                "name": cheapest["name"],
                "price": float(cheapest["price"]),
                "quantity": 1,
            }
        )
        running_total = float(cheapest["price"])

    explanation = (
        f"Selected {len(selected)} item(s) totaling {running_total:.2f} "
        f"within budget {budget:.2f}."
    )
    return selected, explanation


def rank_options(state: RecommendationState) -> RecommendationState:
    menu_items = [m for m in state.get("menu_items", []) if m.get("available", True)]
    budget = float(state.get("budget", 500.0))
    group_size = int(state.get("group_size", 1))
    preferences = state.get("preferences", [])

    if not menu_items:
        return {
            "recommendations": [],
            "explanation": "No available menu items were found for this restaurant.",
        }

    item_by_id = {str(m["id"]): m for m in menu_items}
    llm = _get_llm()

    if llm is not None:
        try:
            prompt = (
                f"User request: {state.get('request', '')}\n"
                f"Budget: {budget}\n"
                f"Group size: {group_size}\n"
                f"Preferences: {preferences}\n"
                f"Menu items (JSON): {json.dumps(menu_items)}\n\n"
                'Respond ONLY with JSON: {"items": [{"id": "<menu_item_id>", "quantity": 1}], "explanation": "..."}'
            )
            ai_msg = llm.invoke(
                [
                    SystemMessage(content=FOOD_RECOMMENDATION_PROMPT),
                    HumanMessage(content=prompt),
                ]
            )
            content = ai_msg.content if isinstance(ai_msg.content, str) else str(ai_msg.content)
            parsed = _extract_json_block(content)
            if parsed and isinstance(parsed.get("items"), list):
                validated: list[dict] = []
                total = 0.0
                for entry in parsed["items"]:
                    item_id = str(entry.get("id", ""))
                    if item_id not in item_by_id:
                        continue
                    qty = max(1, min(20, int(entry.get("quantity", 1))))
                    source = item_by_id[item_id]
                    price = float(source["price"])
                    if total + (price * qty) <= budget:
                        validated.append(
                            {
                                "id": item_id,
                                "name": source["name"],
                                "price": price,
                                "quantity": qty,
                            }
                        )
                        total += price * qty
                if validated:
                    return {
                        "recommendations": validated,
                        "explanation": str(parsed.get("explanation") or ""),
                    }
        except Exception:
            pass

    selected, explanation = _fallback_rank(menu_items, budget, preferences)
    return {
        "recommendations": selected,
        "explanation": explanation,
    }


def format_result(state: RecommendationState) -> RecommendationState:
    recommendations = state.get("recommendations", [])
    explanation = state.get("explanation", "")
    if not explanation:
        total = sum(float(r["price"]) * int(r.get("quantity", 1)) for r in recommendations)
        explanation = f"Recommended {len(recommendations)} option(s) totaling {total:.2f}."
    return {
        "recommendations": recommendations,
        "explanation": explanation,
    }
