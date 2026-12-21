from fastapi import APIRouter, HTTPException

from app.schemas.catalogue import MenuItemRead, RestaurantRead
from app.services.catalogue_service import (
    get_restaurant,
    list_menu_items,
    list_restaurants,
)

router = APIRouter()


@router.get("", response_model=list[RestaurantRead])
def list_restaurants_endpoint():
    return list_restaurants()


@router.get("/{restaurant_id}/menu", response_model=list[MenuItemRead])
async def list_restaurant_menu_endpoint(restaurant_id: str):
    restaurant = get_restaurant(restaurant_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    return await list_menu_items(restaurant_id)
