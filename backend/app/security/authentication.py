"""Password hashing with Argon2id."""

from __future__ import annotations

from functools import cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

# Argon2id, the current recommended password hash, with the library's recommended parameters.
# It is deliberately slow and memory-hungry, which makes guessing passwords expensive.
_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(stored_hash: str) -> bool:
    """True if the hash was made with weaker settings than we use today."""
    try:
        return _hasher.check_needs_rehash(stored_hash)
    except InvalidHashError:
        return True


@cache
def dummy_hash() -> str:
    """A valid hash of a password nobody has.

    When a login names an unknown user we still verify against this, so the response takes the
    same time as for a real user. Otherwise response time reveals which usernames exist.
    """
    return hash_password("jarvis-timing-equaliser")
