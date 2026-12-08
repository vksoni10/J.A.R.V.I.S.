"""Tests for log redaction and formatting."""

import json
import logging
from pathlib import Path

from app.monitoring.logger import (
    JsonFormatter,
    redact,
    reset_request_id,
    set_request_id,
    setup_logging,
)


def test_redact_masks_passwords_and_tokens() -> None:
    assert "hunter2" not in redact("login password=hunter2 ok")
    assert "abc123" not in redact('{"api_key": "abc123"}')
    assert "xyz" not in redact("access_token=xyz")


def test_redact_masks_bearer_headers() -> None:
    cleaned = redact("Authorization: Bearer eyJhbGciOi.payload.sig")
    assert "eyJhbGciOi" not in cleaned
    assert "payload" not in cleaned


def test_redact_keeps_ordinary_text() -> None:
    text = "GET /health -> 200 (3.2 ms), max_tokens=100"
    assert redact(text) == text


def test_json_formatter_outputs_valid_json_with_request_id() -> None:
    token = set_request_id("abc123def456")
    try:
        record = logging.LogRecord("test", logging.INFO, __file__, 1, "token=secret99", None, None)
        record.fields = {"user": "ada", "password": "pw"}
        data = json.loads(JsonFormatter().format(record))
    finally:
        reset_request_id(token)
    assert data["request_id"] == "abc123def456"
    assert data["level"] == "INFO"
    assert "secret99" not in data["message"]
    assert data["fields"] == {"user": "ada", "password": "[REDACTED]"}


def test_setup_logging_is_idempotent(tmp_path: Path) -> None:
    setup_logging("INFO", tmp_path)
    setup_logging("INFO", tmp_path)
    ours = [h for h in logging.getLogger().handlers if getattr(h, "_jarvis_handler", False)]
    assert len(ours) == 2  # one console handler and one file handler, never duplicates
    setup_logging("INFO", None)
    ours = [h for h in logging.getLogger().handlers if getattr(h, "_jarvis_handler", False)]
    assert len(ours) == 1
    assert (tmp_path / "jarvis.log").exists()
