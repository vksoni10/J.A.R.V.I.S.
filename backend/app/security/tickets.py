"""Short-lived, single-use tickets for WebSocket logins.

Browsers cannot attach an Authorization header to a WebSocket connection. So the page first
asks (with its normal token) for a ticket, then opens the socket with ?ticket=... The ticket is
valid for a few seconds and works once, so a copy that leaks into a URL is almost useless.
"""

from __future__ import annotations

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

from app.security.tokens import hash_token


@dataclass(frozen=True)
class TicketInfo:
    user_id: int
    auth_session_id: int


class TicketStore:
    def __init__(
        self,
        ttl_seconds: float = 30.0,
        *,
        clock: Callable[[], float] = time.monotonic,
        max_tickets: int = 1000,
    ) -> None:
        self.ttl_seconds = ttl_seconds
        self._clock = clock
        self._max_tickets = max_tickets
        self._tickets: dict[str, tuple[float, TicketInfo]] = {}

    def __len__(self) -> int:
        return len(self._tickets)

    def issue(self, user_id: int, auth_session_id: int) -> str:
        self._purge()
        while len(self._tickets) >= self._max_tickets:
            del self._tickets[next(iter(self._tickets))]  # drop the oldest
        ticket = secrets.token_urlsafe(24)
        expires = self._clock() + self.ttl_seconds
        self._tickets[hash_token(ticket)] = (expires, TicketInfo(user_id, auth_session_id))
        return ticket

    def consume(self, ticket: str) -> TicketInfo | None:
        """Return who the ticket belongs to, and destroy it. None if unknown, used or expired."""
        entry = self._tickets.pop(hash_token(ticket), None)
        if entry is None:
            return None
        expires, info = entry
        return info if self._clock() < expires else None

    def _purge(self) -> None:
        now = self._clock()
        for key in [k for k, (expires, _) in self._tickets.items() if expires <= now]:
            del self._tickets[key]
