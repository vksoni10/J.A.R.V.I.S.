"""WebSocket plumbing: who is connecting, and who is connected."""

from __future__ import annotations

import logging
from typing import Any, Protocol

from fastapi import WebSocket

from app.config import Settings
from app.database.database import Database
from app.database.models import utcnow
from app.database.repositories import AuthSessionRepository
from app.security.tickets import TicketStore
from app.services.chat_service import ChatIdentity

logger = logging.getLogger(__name__)

POLICY_VIOLATION = 1008  # standard WebSocket close code: "you are not allowed"
TRY_AGAIN_LATER = 1013


def origin_allowed(origin: str | None, allowed: list[str]) -> bool:
    """Browsers send an Origin header on WebSocket connections; a foreign website must not
    be able to open a socket to JARVIS. Non-browser clients send none, which is fine."""
    return origin is None or origin in allowed


async def authenticate_websocket(
    websocket: WebSocket, *, settings: Settings, tickets: TicketStore, db: Database
) -> ChatIdentity | None:
    """Check origin and ticket. On failure the connection is refused and None is returned."""
    if not origin_allowed(websocket.headers.get("origin"), settings.origins):
        logger.warning("WebSocket refused: origin not allowed")
        await websocket.close(code=POLICY_VIOLATION)
        return None
    ticket = websocket.query_params.get("ticket")
    info = tickets.consume(ticket) if ticket else None
    if info is None:
        logger.info("WebSocket refused: missing, used or expired ticket")
        await websocket.close(code=POLICY_VIOLATION)
        return None
    async with db.session() as session:
        found = await AuthSessionRepository(session).find_active_by_id(
            info.auth_session_id, utcnow()
        )
    if found is None or found[1].id != info.user_id:
        await websocket.close(code=POLICY_VIOLATION)
        return None
    return ChatIdentity(
        user_id=info.user_id, username=found[1].username, auth_session_id=info.auth_session_id
    )


class _Sender(Protocol):
    async def send_json(self, data: Any) -> None: ...


class ConnectionManager:
    """Tracks open sockets per user, so later features (reminders, agent progress) can push
    messages to a user, and so one user cannot open unlimited connections."""

    def __init__(self, max_per_user: int = 5) -> None:
        self.max_per_user = max_per_user
        self._sockets: dict[int, list[_Sender]] = {}

    def add(self, user_id: int, socket: _Sender) -> bool:
        sockets = self._sockets.setdefault(user_id, [])
        if len(sockets) >= self.max_per_user:
            return False
        sockets.append(socket)
        return True

    def remove(self, user_id: int, socket: _Sender) -> None:
        sockets = self._sockets.get(user_id, [])
        if socket in sockets:
            sockets.remove(socket)
        if not sockets:
            self._sockets.pop(user_id, None)

    def count(self, user_id: int | None = None) -> int:
        if user_id is not None:
            return len(self._sockets.get(user_id, []))
        return sum(len(s) for s in self._sockets.values())

    async def send_to_user(self, user_id: int, payload: dict[str, Any]) -> int:
        """Send to every open socket of a user; dead sockets are dropped. Returns deliveries."""
        delivered = 0
        for socket in list(self._sockets.get(user_id, [])):
            try:
                await socket.send_json(payload)
            except Exception:
                self.remove(user_id, socket)
            else:
                delivered += 1
        return delivered
