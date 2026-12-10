"""Version 1 API router aggregation."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints.admin import router as admin_router
from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.conversations import router as conversations_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.issues import router as issues_router
from app.api.v1.endpoints.knowledge import router as knowledge_router
from app.api.v1.endpoints.modules_boundary import domain_boundary_routers
from app.api.v1.endpoints.operations import router as ops_router
from app.api.v1.endpoints.system import router as system_router
from app.api.v1.endpoints.tickets import router as tickets_router
from app.api.v1.endpoints.voice import router as voice_router
from app.api.v1.ws import router as ws_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(system_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(admin_router)
api_v1_router.include_router(ws_router)

# Register boundary routes before /knowledge/{article_id} and /tickets/{ticket_id}
for domain_router in domain_boundary_routers:
    api_v1_router.include_router(domain_router)

api_v1_router.include_router(voice_router)
api_v1_router.include_router(conversations_router)
api_v1_router.include_router(knowledge_router)
api_v1_router.include_router(issues_router)
api_v1_router.include_router(tickets_router)
api_v1_router.include_router(ops_router)
