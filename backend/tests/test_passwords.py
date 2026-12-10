"""Tests for Argon2id password hashing (uses cheap settings so the tests stay fast)."""

import pytest
from argon2 import PasswordHasher

from app.security import authentication


@pytest.fixture(autouse=True)
def cheap_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        authentication, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    )


def test_hashes_use_argon2id_and_are_salted() -> None:
    first = authentication.hash_password("correct horse battery")
    second = authentication.hash_password("correct horse battery")
    assert first.startswith("$argon2id$")
    assert first != second  # a fresh random salt each time
    assert "correct horse" not in first


def test_correct_password_verifies_and_wrong_ones_do_not() -> None:
    stored = authentication.hash_password("correct horse battery")
    assert authentication.verify_password(stored, "correct horse battery") is True
    assert authentication.verify_password(stored, "Correct horse battery") is False
    assert authentication.verify_password(stored, "") is False


def test_garbage_hashes_fail_closed() -> None:
    assert authentication.verify_password("not-a-hash", "anything") is False
    assert authentication.verify_password("", "anything") is False


def test_rehash_is_requested_for_weaker_hashes() -> None:
    weak = authentication.hash_password("correct horse battery")
    assert authentication.password_needs_rehash("not-a-hash") is True
    stronger = PasswordHasher(time_cost=2, memory_cost=64, parallelism=1)
    assert stronger.check_needs_rehash(weak) is True


def test_dummy_hash_is_a_valid_hash() -> None:
    assert authentication.dummy_hash().startswith("$argon2id$")
    assert authentication.verify_password(authentication.dummy_hash(), "wrong") is False
