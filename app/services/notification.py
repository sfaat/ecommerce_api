import asyncio
import json
import logging

from fastapi import WebSocket
from sqlalchemy.orm import Session

from app.db.models import Notification

logger = logging.getLogger("notifications")


class ConnectionManager:
    """In-memory WebSocket manager. For multiple workers/servers,
    replace with a Redis pub/sub based broadcaster."""

    def __init__(self):
        self.connections: dict[int, list[WebSocket]] = {}

    async def connect(self, user_id: int, ws: WebSocket):
        await ws.accept()
        self.connections.setdefault(user_id, []).append(ws)

    def disconnect(self, user_id: int, ws: WebSocket):
        if user_id in self.connections:
            try:
                self.connections[user_id].remove(ws)
            except ValueError:
                pass
            if not self.connections[user_id]:
                del self.connections[user_id]

    async def push(self, user_id: int, payload: dict):
        for ws in self.connections.get(user_id, []):
            try:
                await ws.send_text(json.dumps(payload, default=str))
            except Exception:
                logger.warning("Dropped a dead websocket for user %s", user_id)


manager = ConnectionManager()


def create_notification(db: Session, user_id: int, title: str, message: str) -> Notification:
    """Persist a notification. Call push_notification afterwards (or from
    a background task) to deliver it live over WebSocket."""
    notif = Notification(user_id=user_id, title=title, message=message)
    db.add(notif)
    db.flush()  # get the id without committing the caller's transaction
    return notif


def push_notification_sync(user_id: int, payload: dict):
    """Schedule a WS push from sync code (e.g. BackgroundTasks)."""
    try:
        loop = asyncio.get_event_loop()
        loop.create_task(manager.push(user_id, payload))
    except RuntimeError:
        asyncio.run(manager.push(user_id, payload))
