import asyncio
import json
from typing import AsyncGenerator, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from onboardiq.api.dependencies import get_settings
from onboardiq.api.security import decode_access_token
from onboardiq.config.settings import Settings
from onboardiq.services.event_stream_service import event_stream_service

router = APIRouter(prefix="/events", tags=["events"])


@router.get("/stream")
async def stream_events(
    access_token: Optional[str] = Query(default=None),
    settings: Settings = Depends(get_settings),
):
    if settings.enforce_auth:
        if not access_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing access_token query param for event stream.",
            )
        decode_access_token(access_token, settings)

    queue = await event_stream_service.subscribe()

    async def generator() -> AsyncGenerator[str, None]:
        try:
            while True:
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=20)
                    payload = {
                        "event_type": message.event_type,
                        "payload": message.payload,
                        "created_at_utc": message.created_at_utc,
                    }
                    yield f"data: {json.dumps(payload)}\n\n"
                except asyncio.TimeoutError:
                    yield "event: heartbeat\ndata: {}\n\n"
        finally:
            await event_stream_service.unsubscribe(queue)

    return StreamingResponse(generator(), media_type="text/event-stream")
