import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Set


@dataclass
class EventMessage:
    event_type: str
    payload: Dict[str, Any]
    created_at_utc: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class EventStreamService:
    def __init__(self) -> None:
        self._subscribers: Set[asyncio.Queue[EventMessage]] = set()
        self._lock = asyncio.Lock()

    async def subscribe(self) -> asyncio.Queue[EventMessage]:
        queue: asyncio.Queue[EventMessage] = asyncio.Queue()
        async with self._lock:
            self._subscribers.add(queue)
        return queue

    async def unsubscribe(self, queue: asyncio.Queue[EventMessage]) -> None:
        async with self._lock:
            self._subscribers.discard(queue)

    async def publish(self, *, event_type: str, payload: Dict[str, Any]) -> None:
        message = EventMessage(event_type=event_type, payload=payload)
        async with self._lock:
            subscribers = list(self._subscribers)
        for queue in subscribers:
            if queue.qsize() > 100:
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            await queue.put(message)


event_stream_service = EventStreamService()
