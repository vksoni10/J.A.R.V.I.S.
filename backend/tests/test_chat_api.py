"""Tests for the REST chat routes: conversations, messages, search and feedback."""

import pytest
from jarvis_env import ChatEnv

REPLY = "one two three four five six seven eight nine ten"


def start(env: ChatEnv, headers: dict[str, str], content: str = "Explain hash maps") -> dict:
    """Create a conversation by sending a first message; returns the conversation."""
    conversation = env.client.post("/api/conversations", headers=headers, json={}).json()
    sent = env.client.post(
        f"/api/conversations/{conversation['id']}/messages",
        headers=headers,
        json={"content": content},
    )
    assert sent.status_code == 201, sent.text
    return conversation


def test_every_chat_route_needs_a_login(chat_env: ChatEnv) -> None:
    client = chat_env.client
    routes = [
        ("get", "/api/conversations"),
        ("post", "/api/conversations"),
        ("get", "/api/conversations/1"),
        ("patch", "/api/conversations/1"),
        ("delete", "/api/conversations/1"),
        ("get", "/api/conversations/1/messages"),
        ("post", "/api/conversations/1/messages"),
        ("get", "/api/search/messages?q=x"),
        ("put", "/api/messages/1/feedback"),
        ("delete", "/api/messages/1/feedback"),
        ("get", "/api/messages/1/trace"),
    ]
    for method, url in routes:
        assert getattr(client, method)(url).status_code == 401, (method, url)


def test_conversation_lifecycle(chat_env: ChatEnv) -> None:
    client, headers = chat_env.client, chat_env.sign_up()
    created = client.post("/api/conversations", headers=headers, json={"title": "Plans"})
    assert created.status_code == 201 and created.json()["title"] == "Plans"
    conversation_id = created.json()["id"]

    assert [c["title"] for c in client.get("/api/conversations", headers=headers).json()] == [
        "Plans"
    ]
    assert (
        client.get(f"/api/conversations/{conversation_id}", headers=headers).json()["id"]
        == conversation_id
    )

    renamed = client.patch(
        f"/api/conversations/{conversation_id}", headers=headers, json={"title": "Better title"}
    )
    assert renamed.status_code == 200 and renamed.json()["title"] == "Better title"
    assert (
        client.patch(
            f"/api/conversations/{conversation_id}", headers=headers, json={"title": ""}
        ).status_code
        == 422
    )

    assert (
        client.delete(f"/api/conversations/{conversation_id}", headers=headers).status_code == 204
    )
    assert client.get(f"/api/conversations/{conversation_id}", headers=headers).status_code == 404
    assert (
        client.delete(f"/api/conversations/{conversation_id}", headers=headers).status_code == 404
    )
    assert client.get("/api/conversations", headers=headers).json() == []


def test_conversations_are_private_to_their_owner(chat_env: ChatEnv) -> None:
    client = chat_env.client
    ada, bob = chat_env.sign_up("ada"), chat_env.sign_up("bob")
    conversation = start(chat_env, ada, "my secret plan about pineapples")
    cid = conversation["id"]

    assert client.get("/api/conversations", headers=bob).json() == []
    assert client.get(f"/api/conversations/{cid}", headers=bob).status_code == 404
    assert (
        client.patch(f"/api/conversations/{cid}", headers=bob, json={"title": "mine"}).status_code
        == 404
    )
    assert client.delete(f"/api/conversations/{cid}", headers=bob).status_code == 404
    assert client.get(f"/api/conversations/{cid}/messages", headers=bob).status_code == 404
    assert (
        client.post(
            f"/api/conversations/{cid}/messages", headers=bob, json={"content": "hi"}
        ).status_code
        == 404
    )
    assert client.get("/api/search/messages", params={"q": "pineapples"}, headers=bob).json() == []
    # Ada still has everything.
    assert len(client.get(f"/api/conversations/{cid}/messages", headers=ada).json()) == 2


def test_sending_a_message_returns_the_answer_and_saves_both(chat_env: ChatEnv) -> None:
    client, headers = chat_env.client, chat_env.sign_up()
    conversation = client.post("/api/conversations", headers=headers, json={}).json()
    assert conversation["title"] == "New conversation"
    reply = client.post(
        f"/api/conversations/{conversation['id']}/messages",
        headers=headers,
        json={"content": "Explain hash maps"},
    )
    assert reply.status_code == 201
    body = reply.json()
    assert body["role"] == "assistant" and body["content"] == REPLY
    assert body["token_count"] == 10 and body["agent_name"] == "chat"

    messages = client.get(
        f"/api/conversations/{conversation['id']}/messages", headers=headers
    ).json()
    assert [(m["role"], m["content"]) for m in messages] == [
        ("user", "Explain hash maps"),
        ("assistant", REPLY),
    ]
    assert (
        client.get(f"/api/conversations/{conversation['id']}", headers=headers).json()["title"]
        == "Explain hash maps"
    )
    assert chat_env.rows("SELECT COUNT(*) FROM answer_traces") == [(1,)]


def test_follow_up_questions_carry_the_history(chat_env: ChatEnv) -> None:
    client, headers = chat_env.client, chat_env.sign_up()
    conversation = start(chat_env, headers, "What is Python?")
    client.post(
        f"/api/conversations/{conversation['id']}/messages",
        headers=headers,
        json={"content": "And Rust?"},
    )
    roles = [m["role"] for m in chat_env.fake.chat_requests()[-1]["messages"]]
    assert roles == ["system", "user", "assistant", "user"]


def test_message_history_can_be_paged(chat_env: ChatEnv) -> None:
    client, headers = chat_env.client, chat_env.sign_up()
    conversation = start(chat_env, headers, "first")
    for text in ("second", "third"):
        client.post(
            f"/api/conversations/{conversation['id']}/messages",
            headers=headers,
            json={"content": text},
        )
    url = f"/api/conversations/{conversation['id']}/messages"
    newest = client.get(url, headers=headers, params={"limit": 2}).json()
    assert [m["role"] for m in newest] == ["user", "assistant"]
    assert newest[0]["content"] == "third"
    older = client.get(
        url, headers=headers, params={"limit": 2, "before_id": newest[0]["id"]}
    ).json()
    assert [m["content"] for m in older][0] == "second" and len(older) == 2
    assert client.get(url, headers=headers, params={"limit": 0}).status_code == 422


def test_blank_messages_are_rejected(chat_env: ChatEnv) -> None:
    client, headers = chat_env.client, chat_env.sign_up()
    conversation = client.post("/api/conversations", headers=headers, json={}).json()
    url = f"/api/conversations/{conversation['id']}/messages"
    assert client.post(url, headers=headers, json={"content": ""}).status_code == 422
    blank = client.post(url, headers=headers, json={"content": "   "})
    assert blank.status_code == 422 and blank.json()["error"]["code"] == "invalid_input"
    assert chat_env.fake.chat_requests() == []


def test_when_the_model_is_down_the_question_is_still_kept(chat_env: ChatEnv) -> None:
    client, headers = chat_env.client, chat_env.sign_up()
    conversation = client.post("/api/conversations", headers=headers, json={}).json()
    url = f"/api/conversations/{conversation['id']}/messages"
    chat_env.fake.down = True
    failed = client.post(url, headers=headers, json={"content": "are you there?"})
    assert failed.status_code == 503
    assert failed.json()["error"]["code"] == "llm_unavailable"
    chat_env.fake.down = False
    messages = client.get(url, headers=headers).json()
    assert [(m["role"], m["content"]) for m in messages] == [("user", "are you there?")]


def test_search_finds_words_in_questions_and_answers(chat_env: ChatEnv) -> None:
    client, headers = chat_env.client, chat_env.sign_up()
    chat_env.fake.reply = "Binary search halves the range every step"
    start(chat_env, headers, "Tell me about pineapples")
    found = client.get("/api/search/messages", params={"q": "pineapples"}, headers=headers).json()
    assert [h["role"] for h in found] == ["user"] and "[pineapples]" in found[0]["snippet"]
    answers = client.get(
        "/api/search/messages", params={"q": "halves range"}, headers=headers
    ).json()
    assert [h["role"] for h in answers] == ["assistant"]
    assert client.get("/api/search/messages", params={"q": ""}, headers=headers).status_code == 422
    assert (
        client.get(
            "/api/search/messages", params={"q": '"; DROP TABLE messages; --'}, headers=headers
        ).status_code
        == 200
    )


def assistant_message_id(env: ChatEnv, headers: dict[str, str], conversation_id: int) -> int:
    messages = env.client.get(
        f"/api/conversations/{conversation_id}/messages", headers=headers
    ).json()
    return next(m["id"] for m in messages if m["role"] == "assistant")


def test_feedback_can_be_given_changed_and_removed(chat_env: ChatEnv) -> None:
    client, headers = chat_env.client, chat_env.sign_up()
    conversation = start(chat_env, headers)
    message_id = assistant_message_id(chat_env, headers, conversation["id"])
    url = f"/api/messages/{message_id}/feedback"

    up = client.put(url, headers=headers, json={"rating": "up"})
    assert up.status_code == 200 and up.json()["rating"] == "up"
    down = client.put(
        url, headers=headers, json={"rating": "down", "reason": "wrong", "comment": "off by one"}
    )
    assert down.json()["rating"] == "down" and down.json()["reason"] == "wrong"
    assert chat_env.rows("SELECT COUNT(*), MAX(rating), MAX(model) FROM feedback") == [
        (1, "down", "qwen2.5:3b")
    ]

    assert client.delete(url, headers=headers).status_code == 204
    assert client.delete(url, headers=headers).status_code == 404
    assert chat_env.rows("SELECT COUNT(*) FROM feedback") == [(0,)]


def test_feedback_is_validated_and_private(chat_env: ChatEnv) -> None:
    client = chat_env.client
    ada, bob = chat_env.sign_up("ada"), chat_env.sign_up("bob")
    conversation = start(chat_env, ada)
    messages = client.get(f"/api/conversations/{conversation['id']}/messages", headers=ada).json()
    user_message = next(m["id"] for m in messages if m["role"] == "user")
    answer = next(m["id"] for m in messages if m["role"] == "assistant")

    only_answers = client.put(
        f"/api/messages/{user_message}/feedback", headers=ada, json={"rating": "up"}
    )
    assert only_answers.status_code == 422
    for bad in ({"rating": "sideways"}, {"rating": "up", "reason": "bored"}, {}):
        assert (
            client.put(f"/api/messages/{answer}/feedback", headers=ada, json=bad).status_code == 422
        )
    assert (
        client.put(
            f"/api/messages/{answer}/feedback", headers=bob, json={"rating": "up"}
        ).status_code
        == 404
    )
    assert (
        client.put("/api/messages/99999/feedback", headers=ada, json={"rating": "up"}).status_code
        == 404
    )


def test_deleting_a_conversation_removes_its_feedback_and_traces(chat_env: ChatEnv) -> None:
    client, headers = chat_env.client, chat_env.sign_up()
    conversation = start(chat_env, headers)
    message_id = assistant_message_id(chat_env, headers, conversation["id"])
    client.put(f"/api/messages/{message_id}/feedback", headers=headers, json={"rating": "up"})
    assert chat_env.rows("SELECT COUNT(*) FROM feedback") == [(1,)]
    assert chat_env.rows("SELECT COUNT(*) FROM answer_traces") == [(1,)]
    client.delete(f"/api/conversations/{conversation['id']}", headers=headers)
    assert chat_env.rows("SELECT COUNT(*) FROM feedback") == [(0,)]
    assert chat_env.rows("SELECT COUNT(*) FROM answer_traces") == [(0,)]


@pytest.mark.parametrize("bad_id", ["abc", "0x1"])
def test_non_numeric_ids_are_a_validation_error(chat_env: ChatEnv, bad_id: str) -> None:
    headers = chat_env.sign_up()
    assert chat_env.client.get(f"/api/conversations/{bad_id}", headers=headers).status_code == 422
