from fastapi import APIRouter, Depends

from onboardiq.api.dependencies import get_settings
from onboardiq.config.settings import Settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(settings: Settings = Depends(get_settings)):
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
    }