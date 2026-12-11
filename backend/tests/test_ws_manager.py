"""Tests for the WebSocket connection manager and origin check."""

from typing import Any

from app.api.ws import ConnectionManager, origin_allowed


class FakeSocket:
    def __init__(self, broken: bool = False) -> None:
        self.sent: list[Any] = []
        self.broken = broken

    async def send_json(self, data: Any) -> None:
        if self.broken:
            raise ConnectionError("closed")
        self.sent.append(data)


def test_origin_rules() -> None:
    allowed = ["http://127.0.0.1:5173"]
    assert origin_allowed(None, allowed)  # non-browser clients send no Origin
    assert origin_allowed("http://127.0.0.1:5173", allowed)
    assert not origin_allowed("http://evil.example", allowed)
    assert not origin_allowed("http://127.0.0.1:5173.evil.example", allowed)
    assert not origin_allowed("null", allowed)


def test_each_user_has_a_connection_limit() -> None:
    manager = ConnectionManager(max_per_user=2)
    first, second, third = FakeSocket(), FakeSocket(), FakeSocket()
    assert manager.add(1, first) and manager.add(1, second)
    assert not manager.add(1, third)
    assert manager.add(2, third)  # other users have their own allowance
    assert manager.count(1) == 2 and manager.count() == 3
    manager.remove(1, first)
    assert manager.add(1, third) and manager.count(1) == 2


def test_removing_unknown_sockets_is_harmless() -> None:
    manager = ConnectionManager()
    manager.remove(5, FakeSocket())
    assert manager.count() == 0


async def test_messages_reach_every_socket_of_a_user_and_dead_ones_are_dropped() -> None:
    manager = ConnectionManager()
    alive, dead, other = FakeSocket(), FakeSocket(broken=True), FakeSocket()
    manager.add(1, alive)
    manager.add(1, dead)
    manager.add(2, other)
    assert await manager.send_to_user(1, {"type": "reminder"}) == 1
    assert alive.sent == [{"type": "reminder"}] and other.sent == []
    assert manager.count(1) == 1  # the broken socket was removed
    assert await manager.send_to_user(99, {"type": "x"}) == 0
