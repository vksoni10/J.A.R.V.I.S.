"""Tests for settings validation."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import REPO_ROOT, Settings, get_settings, split_list
from app.exceptions import ConfigError


def make(**overrides: object) -> Settings:
    return Settings(_env_file=None, **overrides)  # type: ignore[arg-type]


def test_defaults_are_valid() -> None:
    settings = make()
    assert settings.app_name == "JARVIS"
    assert settings.backend_host == "127.0.0.1"
    assert settings.origins == ["http://127.0.0.1:5173"]
    assert settings.require_approval_for_sensitive_actions is True
    assert settings.docs_enabled is True


def test_port_out_of_range_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make(backend_port=70000)


def test_wildcard_origin_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make(allowed_origins="*")


def test_origin_without_scheme_is_rejected() -> None:
    with pytest.raises(ValidationError):
        make(allowed_origins="localhost:5173")


def test_multiple_origins_are_parsed() -> None:
    settings = make(allowed_origins="http://a.test, https://b.test ,")
    assert settings.origins == ["http://a.test", "https://b.test"]


def test_non_local_bind_needs_explicit_permission() -> None:
    with pytest.raises(ValidationError):
        make(backend_host="0.0.0.0")
    assert make(backend_host="0.0.0.0", allow_non_local_bind=True).backend_host == "0.0.0.0"


def test_only_sqlite_is_supported_for_now() -> None:
    with pytest.raises(ValidationError):
        make(database_url="postgresql://user@host/db")


def test_quiet_hours_format_is_checked() -> None:
    assert make(suggestion_quiet_hours="").suggestion_quiet_hours == ""
    with pytest.raises(ValidationError):
        make(suggestion_quiet_hours="late at night")


def test_ollama_url_is_normalised() -> None:
    assert make(ollama_base_url="http://127.0.0.1:11434/").ollama_base_url == (
        "http://127.0.0.1:11434"
    )


def test_relative_paths_resolve_under_the_repository() -> None:
    settings = make()
    assert settings.resolve_path("./data/exports") == (REPO_ROOT / "data" / "exports").resolve()
    absolute = Path.cwd().resolve()
    assert settings.resolve_path(str(absolute)) == absolute


def test_database_file_is_resolved_from_the_url() -> None:
    settings = make()
    assert settings.database_file == (REPO_ROOT / "data" / "sqlite" / "jarvis.db").resolve()
    assert make(database_url="sqlite:///:memory:").database_file is None


def test_split_list_ignores_blanks() -> None:
    assert split_list(" a, ,b ,, ") == ["a", "b"]
    assert split_list("") == []


def test_bad_environment_value_gives_a_readable_config_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BACKEND_PORT", "99999")
    get_settings.cache_clear()
    try:
        with pytest.raises(ConfigError) as info:
            get_settings()
        assert "BACKEND_PORT" in str(info.value)
    finally:
        get_settings.cache_clear()
