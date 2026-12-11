"""Version 1 API router aggregation."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.models_tts import router as models_tts_router
from app.api.v1.endpoints.qa import router as qa_router
from app.api.v1.endpoints.settings import router as settings_router
from app.api.v1.endpoints.stt import router as stt_router
from app.api.v1.endpoints.system import router as system_router
from app.api.v1.endpoints.translate import router as translate_router
from app.api.v1.endpoints.tts import router as tts_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(system_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(tts_router)
api_v1_router.include_router(stt_router)
api_v1_router.include_router(translate_router)
api_v1_router.include_router(qa_router)
api_v1_router.include_router(settings_router)
api_v1_router.include_router(models_tts_router)
