"""Tests for live chat over WebSocket."""

from typing import Any

import pytest
from jarvis_env import ChatEnv
from starlette.websockets import WebSocketDisconnect

REPLY = "one two three four five six seven eight nine ten"
TERMINAL = ("done", "cancelled", "error")


def read_turn(ws: Any) -> list[dict[str, Any]]:
    """Read frames until the turn ends (done, cancelled or error)."""
    frames = []
    while True:
        frame = ws.receive_json()
        frames.append(frame)
        if frame["type"] in TERMINAL:
            return frames


def ask(ws: Any, content: str, conversation_id: int | None = None) -> list[dict[str, Any]]:
    ws.send_json({"type": "message", "content": content, "conversation_id": conversation_id})
    return read_turn(ws)


def test_the_socket_refuses_strangers(chat_env: ChatEnv) -> None:
    client = chat_env.client
    for url in ("/ws/chat", "/ws/chat?ticket=", "/ws/chat?ticket=not-a-real-ticket"):
        with pytest.raises(WebSocketDisconnect) as info, client.websocket_connect(url):
            pass
        assert info.value.code == 1008


def test_a_ticket_works_only_once(chat_env: ChatEnv) -> None:
    headers = chat_env.sign_up()
    ticket = chat_env.ticket(headers)
    with chat_env.client.websocket_connect(f"/ws/chat?ticket={ticket}") as ws:
        assert ws.receive_json() == {"type": "ready", "user": "ada"}
    with (
        pytest.raises(WebSocketDisconnect),
        chat_env.client.websocket_connect(f"/ws/chat?ticket={ticket}"),
    ):
        pass


def test_pages_from_other_websites_are_refused(chat_env: ChatEnv) -> None:
    headers = chat_env.sign_up()
    with (
        pytest.raises(WebSocketDisconnect) as info,
        chat_env.connect(headers, headers={"origin": "http://evil.example"}),
    ):
        pass
    assert info.value.code == 1008
    with chat_env.connect(headers, headers={"origin": "http://127.0.0.1:5173"}) as ws:
        assert ws.receive_json()["type"] == "ready"


def test_a_message_streams_back_token_by_token(chat_env: ChatEnv) -> None:
    headers = chat_env.sign_up()
    with chat_env.connect(headers) as ws:
        assert ws.receive_json()["type"] == "ready"
        frames = ask(ws, "Explain hash maps")
    kinds = [f["type"] for f in frames]
    assert kinds[:2] == ["conversation", "message_saved"] and kinds[-1] == "done"
    assert kinds.count("token") == 10
    assert "".join(f["content"] for f in frames if f["type"] == "token") == REPLY
    done = frames[-1]
    assert done["message"]["role"] == "assistant" and done["message"]["content"] == REPLY
    assert done["stats"]["model"] == "qwen2.5:3b" and done["stats"]["tokens_per_second"] == 20.0
    assert frames[0]["conversation"]["title"] == "Explain hash maps"


def test_history_survives_the_connection(chat_env: ChatEnv) -> None:
    client, headers = chat_env.client, chat_env.sign_up()
    with chat_env.connect(headers) as ws:
        ws.receive_json()
        conversation_id = ask(ws, "What is Python?")[0]["conversation"]["id"]
    # A brand-new connection (as after reopening the browser) sees the same conversation.
    with chat_env.connect(headers) as ws:
        ws.receive_json()
        frames = ask(ws, "And Rust?", conversation_id)
        assert "conversation" not in [f["type"] for f in frames]  # existing conversation reused
    messages = client.get(f"/api/conversations/{conversation_id}/messages", headers=headers).json()
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]
    assert [m["role"] for m in chat_env.fake.chat_requests()[-1]["messages"]] == [
        "system",
        "user",
        "assistant",
        "user",
    ]


def test_bad_frames_get_an_error_and_the_socket_stays_usable(chat_env: ChatEnv) -> None:
    headers = chat_env.sign_up()
    with chat_env.connect(headers) as ws:
        ws.receive_json()
        for bad in (
            "not json",
            "[1, 2]",
            '{"no_type": true}',
            '{"type": "dance"}',
            '{"type": "message", "content": 5}',
            '{"type": "message", "content": "hi", "conversation_id": "7"}',
            '{"type": "message", "content": "hi", "conversation_id": true}',
        ):
            ws.send_text(bad)
            frame = ws.receive_json()
            assert frame["type"] == "error" and frame["code"] == "invalid_request", bad
        ws.send_bytes(b"\x00\x01")
        assert ws.receive_json()["code"] == "invalid_request"
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}
        assert ask(ws, "still working?")[-1]["type"] == "done"


def test_foreign_and_unknown_conversations_give_not_found(chat_env: ChatEnv) -> None:
    ada, bob = chat_env.sign_up("ada"), chat_env.sign_up("bob")
    with chat_env.connect(ada) as ws:
        ws.receive_json()
        conversation_id = ask(ws, "private")[0]["conversation"]["id"]
    with chat_env.connect(bob) as ws:
        ws.receive_json()
        for target in (conversation_id, 99999):
            error = ask(ws, "let me in", target)[-1]
            assert error["type"] == "error" and error["code"] == "not_found"


def test_a_stopped_model_is_reported_and_chat_recovers(chat_env: ChatEnv) -> None:
    headers = chat_env.sign_up()
    with chat_env.connect(headers) as ws:
        ws.receive_json()
        chat_env.fake.down = True
        error = ask(ws, "hello?")[-1]
        assert error["type"] == "error" and error["code"] == "llm_unavailable"
        assert "Ollama" in error["message"]
        chat_env.fake.down = False
        assert ask(ws, "hello again")[-1]["type"] == "done"


def test_cancel_ends_the_turn_cleanly(chat_env: ChatEnv) -> None:
    headers = chat_env.sign_up()
    with chat_env.connect(headers) as ws:
        ws.receive_json()
        ws.send_json({"type": "message", "content": "tell me everything"})
        ws.send_json({"type": "cancel"})
        frames = read_turn(ws)
        assert frames[-1]["type"] in ("done", "cancelled")  # which one depends on timing
        assert ask(ws, "next question")[-1]["type"] == "done"  # the socket is still fine


def test_logging_out_closes_the_chat(chat_env: ChatEnv) -> None:
    headers = chat_env.sign_up()
    with chat_env.connect(headers) as ws:
        ws.receive_json()
        assert chat_env.client.post("/api/auth/logout", headers=headers).status_code == 204
        ws.send_json({"type": "message", "content": "am I still logged in?"})
        error = ws.receive_json()
        assert error["type"] == "error" and error["code"] == "authentication_required"
        with pytest.raises(WebSocketDisconnect) as info:
            ws.receive_json()
        assert info.value.code == 4401
    assert chat_env.fake.chat_requests() == []  # the model was never asked


def test_each_user_may_only_open_a_few_sockets(chat_env: ChatEnv) -> None:
    chat_env.client.app.state.connections.max_per_user = 2  # type: ignore[attr-defined]
    headers = chat_env.sign_up()
    with chat_env.connect(headers) as first, chat_env.connect(headers) as second:
        assert first.receive_json()["type"] == "ready" and second.receive_json()["type"] == "ready"
        with pytest.raises(WebSocketDisconnect) as info, chat_env.connect(headers):
            pass
        assert info.value.code == 1013
    with chat_env.connect(headers) as again:  # a slot is free once others close
        assert again.receive_json()["type"] == "ready"
