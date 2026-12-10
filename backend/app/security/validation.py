"""Rules for usernames and passwords."""

from __future__ import annotations

import re

from app.exceptions import InvalidInputError

_USERNAME = re.compile(r"[a-z0-9][a-z0-9._-]{2,31}")

# A tiny blocklist of the most common choices. A real deployment would use a large list.
COMMON_PASSWORDS = frozenset(
    {
        "password",
        "password1",
        "password12",
        "password123",
        "password1234",
        "passw0rd123",
        "1234567890",
        "12345678910",
        "123456789012",
        "qwertyuiop",
        "qwerty12345",
        "qwertyuiop123",
        "iloveyou123",
        "letmein1234",
        "welcome1234",
        "admin12345",
        "administrator",
        "changeme123",
        "jarvis12345",
        "ironman12345",
    }
)

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_LENGTH = 128


def normalize_username(username: str) -> str:
    return username.strip().lower()


def validate_username(username: str) -> str:
    """Return the cleaned username, or raise InvalidInputError."""
    name = normalize_username(username)
    if not _USERNAME.fullmatch(name):
        raise InvalidInputError(
            "Username must be 3 to 32 characters: lowercase letters, digits, dot, dash or "
            "underscore, starting with a letter or digit."
        )
    return name


def validate_password(password: str, username: str = "") -> None:
    """Raise InvalidInputError listing every problem with the password."""
    problems: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password) > MAX_PASSWORD_LENGTH:
        problems.append(f"Use at most {MAX_PASSWORD_LENGTH} characters.")
    if password.lower() in COMMON_PASSWORDS:
        problems.append("This password is too common.")
    if username and len(username) >= 3 and username.lower() in password.lower():
        problems.append("The password must not contain your username.")
    if len(set(password)) < 5:
        problems.append("The password is too repetitive.")
    if problems:
        raise InvalidInputError(
            "The password does not meet the requirements.", details={"problems": problems}
        )
