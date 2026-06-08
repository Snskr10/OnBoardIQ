from fastapi import APIRouter

from onboardiq.api.v1.endpoints.auth import router as auth_router
from onboardiq.api.v1.endpoints.events import router as events_router
from onboardiq.api.v1.endpoints.health import router as health_router
from onboardiq.api.v1.endpoints.notifications import router as notifications_router
from onboardiq.api.v1.endpoints.recovery import router as recovery_router
from onboardiq.api.v1.endpoints.voice import router as voice_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(events_router)
router.include_router(health_router)
router.include_router(notifications_router)
router.include_router(recovery_router)
router.include_router(voice_router)