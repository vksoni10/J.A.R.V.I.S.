"""Session tokens: creating them and hashing them for storage. Standard library only."""

from __future__ import annotations

import hashlib
import secrets

TOKEN_PREFIX = "jv_"


def generate_token() -> str:
    """A new random session token (256 bits of randomness). Shown to the client once."""
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """What we store instead of the token. A database leak then reveals no usable tokens.

    A fast hash (SHA-256) is right here, unlike for passwords: the input is already random and
    unguessable, so there is nothing for an attacker to brute-force.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def token_is_plausible(token: str) -> bool:
    """Cheap shape check so obvious garbage never reaches the database."""
    return token.startswith(TOKEN_PREFIX) and 20 <= len(token) <= 128
