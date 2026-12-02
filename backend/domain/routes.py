from fastapi import APIRouter

from domain import equipment_routes, order_routes

router=APIRouter()
router.include_router(equipment_routes.router)
router.include_router(order_routes.router)
