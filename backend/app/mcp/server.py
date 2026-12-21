from mcp.server.fastmcp import FastMCP

from app.agents.graph import run_recommendation
from app.services.catalogue_service import list_menu_items, list_restaurants

mcp = FastMCP("GatePool")


@mcp.tool()
def list_restaurants_mcp() -> list[dict]:
    """List available campus restaurants and their minimum order amounts."""
    return list_restaurants()


@mcp.tool()
async def get_restaurant_menu_mcp(restaurant_id: str) -> list[dict]:
    """Fetch menu items and prices for a restaurant."""
    return await list_menu_items(restaurant_id)


@mcp.tool()
async def recommend_food_mcp(
    restaurant_id: str,
    request: str,
    budget: float | None = None,
    group_size: int = 1,
) -> dict:
    """Advisory food recommendations from real menu items; never modifies carts or checkout."""
    result = await run_recommendation(
        restaurant_id=restaurant_id,
        request=request,
        budget=budget,
        group_size=group_size,
    )
    return {
        "recommendations": result.get("recommendations", []),
        "explanation": result.get("explanation", ""),
    }


if __name__ == "__main__":
    mcp.run()
