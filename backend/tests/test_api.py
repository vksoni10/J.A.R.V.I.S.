"""Tests for the HTTP layer: health check, error format, CORS and host protection."""

from fastapi.testclient import TestClient

from app import __version__
from app.config import Settings
from app.exceptions import NotFoundError
from app.main import create_app


def test_health_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "JARVIS"
    assert body["version"] == __version__
    assert body["environment"] == "test"
    assert body["uptime_seconds"] >= 0
    assert "timestamp" in body


def test_health_does_not_leak_paths_or_settings(client: TestClient) -> None:
    text = client.get("/health").text.lower()
    for word in ("sqlite", "ollama", "password", "backend", "c:\\"):
        assert word not in text


def test_every_response_has_request_id_and_security_headers(client: TestClient) -> None:
    response = client.get("/health")
    assert len(response.headers["x-request-id"]) == 12
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"


def test_request_ids_are_unique(client: TestClient) -> None:
    first = client.get("/health").headers["x-request-id"]
    second = client.get("/health").headers["x-request-id"]
    assert first != second


def test_unknown_route_returns_structured_404(client: TestClient) -> None:
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "http_404"
    assert error["request_id"] == response.headers["x-request-id"]


def test_validation_errors_are_structured_and_do_not_echo_input(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/needs-int")
    async def needs_int(x: int) -> dict[str, int]:
        return {"x": x}

    response = TestClient(app).get("/needs-int", params={"x": "secret-value"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["location"] == ["query", "x"]
    assert "secret-value" not in response.text


def test_application_errors_use_their_status_and_code(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/missing")
    async def missing() -> None:
        raise NotFoundError("Document 7 was not found.")

    response = TestClient(app).get("/missing")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["message"] == "Document 7 was not found."
    assert error["request_id"] == response.headers["x-request-id"]


def test_unexpected_errors_return_500_without_leaking_details(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("database password is hunter2")

    response = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "hunter2" not in response.text
    assert response.headers["x-request-id"]


def test_cors_allows_the_configured_origin(client: TestClient) -> None:
    response = client.options(
        "/health",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


def test_cors_rejects_other_origins(client: TestClient) -> None:
    response = client.options(
        "/health",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in response.headers


def test_unknown_host_header_is_rejected(client: TestClient) -> None:
    response = client.get("/health", headers={"host": "evil.example"})
    assert response.status_code == 400


def test_api_docs_are_disabled_in_production() -> None:
    settings = Settings(_env_file=None, app_env="production", log_to_file=False)
    client = TestClient(create_app(settings), base_url="http://127.0.0.1")
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
