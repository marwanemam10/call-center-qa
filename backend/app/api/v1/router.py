from fastapi import APIRouter

from app.api.v1.routes import health, reference, calls, tickets

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(reference.router)
api_router.include_router(tickets.router)
api_router.include_router(calls.router)