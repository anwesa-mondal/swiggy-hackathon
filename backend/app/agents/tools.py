from langchain_core.tools import tool

from app.services.catalogue_service import list_menu_items, list_restaurants


@tool
def get_restaurants_tool() -> list[dict]:
    """List available restaurants with their location and minimum order amount."""
    return list_restaurants()


@tool
async def get_menu_items_tool(restaurant_id: str) -> list[dict]:
    """Fetch menu items and prices for a given restaurant ID."""
    return await list_menu_items(restaurant_id)
