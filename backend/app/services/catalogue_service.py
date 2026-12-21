import json

from app.integrations.redis import get_redis
from app.integrations.supabase import get_supabase

MENU_CACHE_TTL_SECONDS = 300


def list_gates(college_id: str | None = None) -> list[dict]:
    query = get_supabase().table("gates").select("id, college_id, gate_name")
    if college_id:
        query = query.eq("college_id", college_id)
    response = query.order("gate_name").execute()
    return response.data or []


def list_restaurants() -> list[dict]:
    response = (
        get_supabase()
        .table("restaurants")
        .select("id, name, location, minimum_order")
        .order("name")
        .execute()
    )
    return response.data or []


def get_restaurant(restaurant_id: str) -> dict | None:
    response = (
        get_supabase()
        .table("restaurants")
        .select("id, name, location, minimum_order")
        .eq("id", restaurant_id)
        .maybe_single()
        .execute()
    )
    return response.data if response is not None else None


async def list_menu_items(restaurant_id: str) -> list[dict]:
    cache_key = f"menu:{restaurant_id}"
    try:
        redis = await get_redis()
        cached = await redis.get(cache_key)
        if cached is not None:
            return json.loads(cached)
    except Exception:
        pass

    response = (
        get_supabase()
        .table("menu_items")
        .select("id, restaurant_id, name, price, available")
        .eq("restaurant_id", restaurant_id)
        .order("name")
        .execute()
    )
    items = response.data or []

    try:
        redis = await get_redis()
        await redis.set(cache_key, json.dumps(items), ex=MENU_CACHE_TTL_SECONDS)
    except Exception:
        pass

    return items
