"""Step 25 personas, feedback analytics/export and explainability API tests."""

from jarvis_env import ChatEnv


def test_persona_switch_changes_prompt_model_voice_and_trace(chat_env: ChatEnv) -> None:
    client = chat_env.client
    headers = chat_env.sign_up()
    app = client.app
    app.state.voice.status = lambda: {
        "voices": [{"id": "en_US-test", "language": "en_US", "name": "Test voice"}]
    }

    listing = client.get("/api/personas", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["personas"][0]["name"] == "JARVIS"
    created = client.post(
        "/api/personas",
        headers=headers,
        json={
            "name": "Tutor",
            "instructions": "Explain ideas with a short example.",
            "model_name": "qwen3:4b",
            "voice_id": "en_US-test",
            "voice_speed": 0.9,
        },
    )
    assert created.status_code == 201, created.text
    persona = created.json()
    assert persona["voice_id"] == "en_US-test" and persona["voice_speed"] == 0.9
    selected = client.put(
        "/api/personas/active", headers=headers, json={"persona_id": persona["id"]}
    )
    assert selected.status_code == 200

    conversation = client.post("/api/conversations", headers=headers, json={}).json()
    answer = client.post(
        f"/api/conversations/{conversation['id']}/messages",
        headers=headers,
        json={"content": "What is a set?"},
    )
    assert answer.status_code == 201
    assert chat_env.fake.chat_requests()[-1]["model"] == "qwen3:4b"
    assert "short example" in chat_env.fake.chat_requests()[-1]["messages"][0]["content"]
    trace = client.get(f"/api/messages/{answer.json()['id']}/trace", headers=headers)
    assert trace.status_code == 200
    assert trace.json()["model"] == "qwen3:4b"
    assert trace.json()["persona_name"] == "Tutor"
    assert trace.json()["agents"] == ["router", "chat"]


def test_feedback_analytics_and_export_are_private_and_use_saved_answers(
    chat_env: ChatEnv,
) -> None:
    client = chat_env.client
    owner = chat_env.sign_up("owner")
    other = chat_env.sign_up("other")
    conversation = client.post("/api/conversations", headers=owner, json={}).json()
    answer = client.post(
        f"/api/conversations/{conversation['id']}/messages",
        headers=owner,
        json={"content": "Define a tree."},
    ).json()
    rated = client.put(
        f"/api/messages/{answer['id']}/feedback",
        headers=owner,
        json={"rating": "up"},
    )
    assert rated.status_code == 200
    analytics = client.get("/api/feedback/analytics", headers=owner)
    assert analytics.json()["total"] == 1
    assert analytics.json()["ratings"] == {"up": 1, "down": 0}
    records = client.get("/api/feedback/export", headers=owner).json()["records"]
    assert records[0]["prompt"] == "Define a tree."
    assert records[0]["answer"] == answer["content"]
    assert records[0]["rating"] == "up"
    assert client.get("/api/feedback/analytics", headers=other).json()["total"] == 0
    assert client.get("/api/feedback/export", headers=other).json()["records"] == []


def test_trace_does_not_expose_another_users_message(chat_env: ChatEnv) -> None:
    client = chat_env.client
    owner = chat_env.sign_up("trace-owner")
    other = chat_env.sign_up("trace-other")
    conversation = client.post("/api/conversations", headers=owner, json={}).json()
    answer = client.post(
        f"/api/conversations/{conversation['id']}/messages",
        headers=owner,
        json={"content": "Explain a queue."},
    ).json()
    assert client.get(f"/api/messages/{answer['id']}/trace", headers=other).status_code == 404
