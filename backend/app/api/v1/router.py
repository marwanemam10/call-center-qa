from fastapi import APIRouter

from app.api.v1.routes import (
    analysis,
    auth,
    calls,
    dashboard,
    monitoring,
    notifications,
    qc,
    reference,
    selections,
    settings,
    tickets,
    users,
)

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(settings.router)
api_router.include_router(reference.router)
api_router.include_router(tickets.router)
api_router.include_router(calls.router)
api_router.include_router(selections.router)
api_router.include_router(analysis.router)
api_router.include_router(qc.router)
api_router.include_router(notifications.router)
api_router.include_router(monitoring.router)
api_router.include_router(dashboard.router)
