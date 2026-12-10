"""Tests for the pure security building blocks: tokens, validation, throttle, tickets, roles."""

import pytest

from app.exceptions import InvalidInputError, TooManyRequestsError
from app.security.authorization import PERMISSIONS, has_permission, permissions_for
from app.security.rate_limit import LoginThrottle
from app.security.tickets import TicketStore
from app.security.tokens import (
    TOKEN_PREFIX,
    generate_token,
    hash_token,
    token_is_plausible,
)
from app.security.validation import validate_password, validate_username


class FakeClock:
    """A clock the test controls, so time-based rules can be tested instantly."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


# --- tokens ---------------------------------------------------------------------------------


def test_tokens_are_unique_prefixed_and_long() -> None:
    tokens = {generate_token() for _ in range(200)}
    assert len(tokens) == 200
    for token in tokens:
        assert token.startswith(TOKEN_PREFIX)
        assert len(token) >= 40
        assert token_is_plausible(token)


def test_token_hash_is_stable_and_not_the_token() -> None:
    token = generate_token()
    assert hash_token(token) == hash_token(token)
    assert hash_token(token) != token
    assert len(hash_token(token)) == 64
    assert hash_token(token) != hash_token(generate_token())


def test_implausible_tokens_are_rejected_early() -> None:
    for bad in ("", "abc", "jv_", "x" * 50, "jv_" + "a" * 500):
        assert token_is_plausible(bad) is False


# --- validation -----------------------------------------------------------------------------


def test_usernames_are_normalised_and_checked() -> None:
    assert validate_username("  Ada.Lovelace ") == "ada.lovelace"
    for bad in ("ab", "has space", "semi;colon", "-leading", "x" * 33, "", "naïve"):
        with pytest.raises(InvalidInputError):
            validate_username(bad)


def test_good_passwords_pass() -> None:
    validate_password("correct horse battery staple", "ada")
    validate_password("Tr1cky-but-long-enough!")


def test_weak_passwords_report_every_problem() -> None:
    cases = {
        "short": "at least",
        "password123": "common",
        "xxxxxxxxxxxx": "repetitive",
        "ada-is-the-best": "username",
        "a" * 129: "at most",
    }
    for password, expected in cases.items():
        with pytest.raises(InvalidInputError) as info:
            validate_password(password, "ada")
        problems = " ".join(info.value.details["problems"])  # type: ignore[index]
        assert expected in problems


# --- login throttle -------------------------------------------------------------------------


def test_throttle_allows_attempts_below_the_limit() -> None:
    throttle = LoginThrottle(3, 600, clock=FakeClock())
    throttle.record_failure("user:ada")
    throttle.record_failure("user:ada")
    throttle.check("user:ada")  # two failures of three: still allowed


def test_throttle_locks_at_the_limit_and_says_for_how_long() -> None:
    clock = FakeClock()
    throttle = LoginThrottle(3, 100, clock=clock)
    for second in (0, 10, 20):
        clock.now = second
        throttle.record_failure("user:ada")
    clock.now = 30
    with pytest.raises(TooManyRequestsError) as info:
        throttle.check("user:ada")
    assert info.value.headers == {"Retry-After": "70"}  # the oldest failure expires at t=100


def test_throttle_unlocks_when_failures_age_out() -> None:
    clock = FakeClock()
    throttle = LoginThrottle(2, 100, clock=clock)
    throttle.record_failure("k")
    throttle.record_failure("k")
    with pytest.raises(TooManyRequestsError):
        throttle.check("k")
    clock.now = 101
    throttle.check("k")


def test_throttle_reset_and_independent_keys() -> None:
    throttle = LoginThrottle(2, 100, clock=FakeClock())
    throttle.record_failure("user:ada")
    throttle.record_failure("user:ada")
    throttle.check("user:bob")  # other keys are unaffected
    throttle.reset("user:ada")
    throttle.check("user:ada")


def test_throttle_accepts_a_custom_limit_per_check() -> None:
    throttle = LoginThrottle(2, 100, clock=FakeClock())
    for _ in range(3):
        throttle.record_failure("ip:1.2.3.4")
    with pytest.raises(TooManyRequestsError):
        throttle.check("ip:1.2.3.4")
    throttle.check("ip:1.2.3.4", limit=8)


def test_throttle_memory_stays_bounded() -> None:
    throttle = LoginThrottle(5, 100, clock=FakeClock(), max_keys=50)
    for n in range(500):
        throttle.record_failure(f"user:random{n}")
    assert len(throttle) <= 50


# --- websocket tickets ----------------------------------------------------------------------


def test_ticket_works_once() -> None:
    store = TicketStore(clock=FakeClock())
    ticket = store.issue(user_id=7, auth_session_id=3)
    info = store.consume(ticket)
    assert info is not None and (info.user_id, info.auth_session_id) == (7, 3)
    assert store.consume(ticket) is None


def test_ticket_expires() -> None:
    clock = FakeClock()
    store = TicketStore(ttl_seconds=30, clock=clock)
    ticket = store.issue(1, 1)
    clock.now = 31
    assert store.consume(ticket) is None


def test_unknown_tickets_are_rejected() -> None:
    store = TicketStore(clock=FakeClock())
    assert store.consume("not-a-ticket") is None
    assert store.consume("") is None


def test_ticket_store_is_bounded() -> None:
    store = TicketStore(clock=FakeClock(), max_tickets=3)
    first = store.issue(1, 1)
    for _ in range(5):
        store.issue(1, 1)
    assert len(store) <= 3
    assert store.consume(first) is None  # the oldest was evicted


# --- roles ----------------------------------------------------------------------------------


def test_admin_has_every_permission_and_users_have_fewer() -> None:
    for permission in PERMISSIONS:
        assert has_permission("admin", permission)
    assert has_permission("user", "manage_tasks")
    assert not has_permission("user", "delete_files")
    assert not has_permission("user", "execute_tools")
    assert permissions_for("user") < permissions_for("admin")


def test_unknown_roles_have_no_permissions() -> None:
    assert permissions_for("wizard") == frozenset()
    assert not has_permission("wizard", "read_documents")
