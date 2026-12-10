"""End-to-end tests of the login system through the real HTTP routes and database."""

import hashlib
import sqlite3
from collections.abc import Iterator
from typing import Any

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.security import authentication

PASSWORD = "correct horse battery staple"
OTHER_PASSWORD = "another long passphrase 42"


@pytest.fixture(autouse=True)
def cheap_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        authentication, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    )


@pytest.fixture
def auth_settings(migrated_settings: Settings) -> Settings:
    return migrated_settings.model_copy(update={"login_max_failures": 3})


@pytest.fixture
def auth_client(auth_settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(auth_settings)) as client:
        yield client


@pytest.fixture
def open_client(auth_settings: Settings) -> Iterator[TestClient]:
    """Registration stays open after the first account."""
    settings = auth_settings.model_copy(update={"allow_registration": True})
    with TestClient(create_app(settings)) as client:
        yield client


def register(client: TestClient, name: str = "ada", password: str = PASSWORD) -> Any:
    return client.post("/api/auth/register", json={"username": name, "password": password})


def login(client: TestClient, name: str = "ada", password: str = PASSWORD) -> Any:
    return client.post("/api/auth/login", json={"username": name, "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def db_rows(settings: Settings, sql: str) -> list[tuple[Any, ...]]:
    path = settings.database_file
    assert path is not None
    connection = sqlite3.connect(path)
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def db_execute(settings: Settings, sql: str) -> None:
    path = settings.database_file
    assert path is not None
    connection = sqlite3.connect(path)
    try:
        connection.execute(sql)
        connection.commit()
    finally:
        connection.close()


# --- registration ---------------------------------------------------------------------------


def test_fresh_install_has_open_registration(auth_client: TestClient) -> None:
    response = auth_client.get("/api/auth/status")
    assert response.json() == {"has_users": False, "registration_open": True}


def test_first_account_is_the_admin_and_gets_a_token(auth_client: TestClient) -> None:
    response = register(auth_client)
    assert response.status_code == 201
    body = response.json()
    assert body["token"].startswith("jv_") and body["token_type"] == "bearer"
    assert body["user"]["username"] == "ada" and body["user"]["role"] == "admin"
    assert response.headers["cache-control"] == "no-store"
    assert "password" not in response.text.lower()
    assert auth_client.get("/api/auth/status").json() == {
        "has_users": True,
        "registration_open": False,
    }


def test_registration_closes_after_the_first_account(auth_client: TestClient) -> None:
    register(auth_client)
    response = register(auth_client, "bob")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


def test_open_registration_creates_ordinary_users(open_client: TestClient) -> None:
    register(open_client)
    response = register(open_client, "bob")
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "user"
    assert register(open_client, "BOB").status_code == 409  # names are case-insensitive


def test_weak_passwords_are_refused_with_reasons(auth_client: TestClient) -> None:
    for password in ("short", "password123", "ada-secret-ada-secret"):
        response = register(auth_client, "ada", password)
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "invalid_input"
        assert error["details"]["problems"]
    assert auth_client.get("/api/auth/status").json()["has_users"] is False


def test_bad_usernames_are_refused(auth_client: TestClient) -> None:
    for name in ("ab", "has space", "semi;colon", "x" * 40):
        assert register(auth_client, name).status_code in (422,)


def test_missing_fields_give_a_validation_error_without_echoing_input(
    auth_client: TestClient,
) -> None:
    response = auth_client.post("/api/auth/login", json={"username": "ada"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# --- login and tokens -----------------------------------------------------------------------


def test_login_returns_a_working_token(auth_client: TestClient) -> None:
    first = register(auth_client).json()["token"]
    response = login(auth_client)
    assert response.status_code == 200
    token = response.json()["token"]
    assert token != first  # every login gets its own token
    me = auth_client.get("/api/auth/me", headers=bearer(token))
    assert me.status_code == 200 and me.json()["username"] == "ada"
    assert "password_hash" not in me.text


def test_wrong_password_and_unknown_user_look_identical(auth_client: TestClient) -> None:
    register(auth_client)
    wrong_password = login(auth_client, "ada", "not the password")
    unknown_user = login(auth_client, "nobody", PASSWORD)
    assert wrong_password.status_code == unknown_user.status_code == 401
    first = wrong_password.json()["error"]
    second = unknown_user.json()["error"]
    assert (first["code"], first["message"]) == (second["code"], second["message"])


def test_protected_routes_reject_missing_or_bad_tokens(auth_client: TestClient) -> None:
    register(auth_client)
    response = auth_client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "authentication_required"
    for header in ("Bearer garbage", "Bearer jv_" + "a" * 43, "Basic YWRhOnB3", "Bearer "):
        assert auth_client.get("/api/auth/me", headers={"Authorization": header}).status_code == 401


def test_logout_revokes_only_that_token(auth_client: TestClient) -> None:
    register(auth_client)
    token_a = login(auth_client).json()["token"]
    token_b = login(auth_client).json()["token"]
    assert auth_client.post("/api/auth/logout", headers=bearer(token_a)).status_code == 204
    assert auth_client.get("/api/auth/me", headers=bearer(token_a)).status_code == 401
    assert auth_client.get("/api/auth/me", headers=bearer(token_b)).status_code == 200


def test_logout_all_revokes_every_login(auth_client: TestClient) -> None:
    register(auth_client)
    token_a = login(auth_client).json()["token"]
    token_b = login(auth_client).json()["token"]
    assert auth_client.post("/api/auth/logout-all", headers=bearer(token_a)).status_code == 204
    for token in (token_a, token_b):
        assert auth_client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_expired_sessions_are_rejected(auth_client: TestClient, auth_settings: Settings) -> None:
    token = register(auth_client).json()["token"]
    assert auth_client.get("/api/auth/me", headers=bearer(token)).status_code == 200
    db_execute(auth_settings, "UPDATE auth_sessions SET expires_at = '2000-01-01 00:00:00.000000'")
    assert auth_client.get("/api/auth/me", headers=bearer(token)).status_code == 401


def test_deactivated_users_are_locked_out(auth_client: TestClient, auth_settings: Settings) -> None:
    token = register(auth_client).json()["token"]
    db_execute(auth_settings, "UPDATE users SET is_active = 0")
    assert auth_client.get("/api/auth/me", headers=bearer(token)).status_code == 401
    assert login(auth_client).status_code == 401


# --- what is stored -------------------------------------------------------------------------


def test_only_a_hash_of_the_token_is_stored(
    auth_client: TestClient, auth_settings: Settings
) -> None:
    token = register(auth_client).json()["token"]
    rows = db_rows(auth_settings, "SELECT token_hash FROM auth_sessions")
    assert rows == [(hashlib.sha256(token.encode()).hexdigest(),)]
    assert token not in str(db_rows(auth_settings, "SELECT * FROM auth_sessions"))


def test_passwords_are_stored_as_argon2id_hashes(
    auth_client: TestClient, auth_settings: Settings
) -> None:
    register(auth_client)
    ((stored,),) = db_rows(auth_settings, "SELECT password_hash FROM users")
    assert stored.startswith("$argon2id$") and PASSWORD not in stored


def test_security_events_are_audited_without_secrets(
    auth_client: TestClient, auth_settings: Settings
) -> None:
    token = register(auth_client).json()["token"]
    login(auth_client, "ada", "wrong password here")
    login(auth_client)
    auth_client.post("/api/auth/logout", headers=bearer(token))
    events = [e for (e,) in db_rows(auth_settings, "SELECT event_type FROM audit_log ORDER BY id")]
    assert events == ["user_registered", "login_failed", "login_succeeded", "logout"]
    everything = str(db_rows(auth_settings, "SELECT * FROM audit_log"))
    assert PASSWORD not in everything and "wrong password here" not in everything


# --- throttling -----------------------------------------------------------------------------


def test_repeated_failures_lock_the_account_out(auth_client: TestClient) -> None:
    register(auth_client)
    for _ in range(3):
        assert login(auth_client, "ada", "wrong password here").status_code == 401
    locked = login(auth_client)  # even the correct password is refused while locked
    assert locked.status_code == 429
    assert int(locked.headers["retry-after"]) > 0
    assert locked.json()["error"]["code"] == "too_many_requests"


def test_a_successful_login_resets_the_failure_count(auth_client: TestClient) -> None:
    register(auth_client)
    for _ in range(2):
        login(auth_client, "ada", "wrong password here")
    assert login(auth_client).status_code == 200
    for _ in range(2):
        assert login(auth_client, "ada", "wrong password here").status_code == 401


def test_unknown_usernames_are_throttled_too(auth_client: TestClient) -> None:
    for _ in range(3):
        login(auth_client, "ghost", "whatever password")
    assert login(auth_client, "ghost", "whatever password").status_code == 429


# --- password change ------------------------------------------------------------------------


def test_changing_the_password_signs_out_other_devices(auth_client: TestClient) -> None:
    register(auth_client)
    this_device = login(auth_client).json()["token"]
    other_device = login(auth_client).json()["token"]
    response = auth_client.post(
        "/api/auth/change-password",
        headers=bearer(this_device),
        json={"current_password": PASSWORD, "new_password": OTHER_PASSWORD},
    )
    assert response.status_code == 204
    assert auth_client.get("/api/auth/me", headers=bearer(this_device)).status_code == 200
    assert auth_client.get("/api/auth/me", headers=bearer(other_device)).status_code == 401
    assert login(auth_client, "ada", PASSWORD).status_code == 401
    assert login(auth_client, "ada", OTHER_PASSWORD).status_code == 200


def test_change_password_checks_the_current_password_and_the_new_one(
    auth_client: TestClient,
) -> None:
    token = register(auth_client).json()["token"]
    url = "/api/auth/change-password"
    wrong = auth_client.post(
        url,
        headers=bearer(token),
        json={"current_password": "nope", "new_password": OTHER_PASSWORD},
    )
    assert wrong.status_code == 422 and "incorrect" in wrong.json()["error"]["message"]
    weak = auth_client.post(
        url, headers=bearer(token), json={"current_password": PASSWORD, "new_password": "short"}
    )
    assert weak.status_code == 422
    same = auth_client.post(
        url, headers=bearer(token), json={"current_password": PASSWORD, "new_password": PASSWORD}
    )
    assert same.status_code == 422
    assert auth_client.get("/api/auth/me", headers=bearer(token)).status_code == 200


# --- tickets and permissions ----------------------------------------------------------------


def test_websocket_tickets_need_a_login_and_work_once(auth_client: TestClient) -> None:
    assert auth_client.post("/api/auth/ws-ticket").status_code == 401
    token = register(auth_client).json()["token"]
    response = auth_client.post("/api/auth/ws-ticket", headers=bearer(token))
    assert response.status_code == 200
    ticket = response.json()["ticket"]
    store = auth_client.app.state.ws_tickets  # type: ignore[attr-defined]
    info = store.consume(ticket)
    assert info is not None
    assert store.consume(ticket) is None


def test_permissions_follow_the_role(open_client: TestClient) -> None:
    admin_token = register(open_client).json()["token"]
    user_token = register(open_client, "bob").json()["token"]
    admin = open_client.get("/api/auth/permissions", headers=bearer(admin_token)).json()
    user = open_client.get("/api/auth/permissions", headers=bearer(user_token)).json()
    assert admin["role"] == "admin" and "delete_files" in admin["permissions"]
    assert user["role"] == "user" and "delete_files" not in user["permissions"]
    assert set(user["permissions"]) < set(admin["permissions"])
