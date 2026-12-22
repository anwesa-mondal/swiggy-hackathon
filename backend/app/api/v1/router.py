from fastapi import APIRouter
from app.api.v1.endpoints import discovery
from app.api.v1.endpoints import bids, party, group_payment

from app.api.v1.endpoints import (
    cart,
    deliveries,
    delivery_persons,
    gates,
    groups,
    notifications,
    payments,
    recommendations,
    restaurants,
    students,
)

api_router = APIRouter()
api_router.include_router(discovery.router, prefix="/campus", tags=["campus"])
api_router.include_router(group_payment.router, prefix="/groups", tags=["groups"])
api_router.include_router(bids.router, prefix="/campus-bids", tags=["campus-bids"])
api_router.include_router(party.router, prefix="/chat-to-cart", tags=["chat-to-cart"])
api_router.include_router(students.router, prefix="/students", tags=["students"])
api_router.include_router(gates.router, prefix="/gates", tags=["gates"])
api_router.include_router(restaurants.router, prefix="/restaurants", tags=["restaurants"])
api_router.include_router(groups.router, prefix="/groups", tags=["groups"])
api_router.include_router(cart.router, prefix="/cart", tags=["cart"])
api_router.include_router(
    recommendations.router, prefix="/recommendations", tags=["recommendations"]
)
api_router.include_router(
    delivery_persons.router, prefix="/delivery-persons", tags=["delivery-persons"]
)
api_router.include_router(deliveries.router, prefix="/deliveries", tags=["deliveries"])
api_router.include_router(
    notifications.router, prefix="/notifications", tags=["notifications"]
)
api_router.include_router(payments.router, prefix="/payments", tags=["payments"])
