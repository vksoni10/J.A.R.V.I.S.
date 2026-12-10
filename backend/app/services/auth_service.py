"""Registration, login, logout and session checks.

Design rules:
- A wrong username and a wrong password produce the *same* answer in the *same* time, so an
  attacker learns nothing about which usernames exist.
- Failed attempts are counted and, past a limit, refused before any password is checked.
- Every security event is written to the audit log.
- Only a hash of each session token is stored, so the database alone cannot be used to log in.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database.models import AuthSession, User, utcnow
from app.database.repositories import AuditRepository, AuthSessionRepository, UserRepository
from app.exceptions import AuthenticationError, InvalidInputError, PermissionDeniedError
from app.security.authentication import (
    dummy_hash,
    hash_password,
    password_needs_rehash,
    verify_password,
)
from app.security.rate_limit import LoginThrottle
from app.security.tokens import generate_token, hash_token, token_is_plausible
from app.security.validation import normalize_username, validate_password, validate_username

LAST_SEEN_UPDATE_SECONDS = 60
STALE_AFTER = timedelta(days=7)
IP_FAILURE_MULTIPLIER = 4  # an address may fail more often than one username before locking


@dataclass(frozen=True)
class AuthContext:
    """Who is making this request, and through which login."""

    user: User
    auth_session: AuthSession


@dataclass(frozen=True)
class AuthResult:
    token: str  # shown to the client once; never stored
    auth_session: AuthSession
    user: User


async def _hash(password: str) -> str:
    # Argon2 is deliberately slow; run it off the event loop so other requests keep flowing.
    return await asyncio.to_thread(hash_password, password)


async def _verify(stored_hash: str, password: str) -> bool:
    return await asyncio.to_thread(verify_password, stored_hash, password)


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings, throttle: LoginThrottle) -> None:
        self.session = session
        self.settings = settings
        self.throttle = throttle
        self.users = UserRepository(session)
        self.sessions = AuthSessionRepository(session)
        self.audit = AuditRepository(session)

    async def status(self) -> tuple[bool, bool]:
        """(has_users, registration_open). The first account can always be created."""
        has_users = await self.users.count() > 0
        return has_users, (not has_users) or self.settings.allow_registration

    async def register(
        self,
        username: str,
        password: str,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuthResult:
        name = validate_username(username)
        validate_password(password, name)
        has_users, registration_open = await self.status()
        if not registration_open:
            raise PermissionDeniedError("Registration is closed.")
        user = await self.users.create(
            name, await _hash(password), role="user" if has_users else "admin"
        )
        await self.audit.record(
            "user_registered", user_id=user.id, details={"role": user.role}, ip_address=ip_address
        )
        result = await self._start_session(user, ip_address, user_agent)
        await self.session.commit()
        return result

    async def login(
        self,
        username: str,
        password: str,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuthResult:
        name = normalize_username(username)
        user_key = f"user:{name}"
        ip_key = f"ip:{ip_address or 'unknown'}"
        # Refuse locked-out callers before doing any work, so they learn nothing from timing.
        self.throttle.check(user_key)
        self.throttle.check(ip_key, limit=self.throttle.max_failures * IP_FAILURE_MULTIPLIER)

        user = await self.users.get_by_username(name)
        # Always verify against *some* hash so unknown users cost the same time as real ones.
        password_ok = await _verify(user.password_hash if user else dummy_hash(), password)
        if user is None or not password_ok or not user.is_active:
            self.throttle.record_failure(user_key)
            self.throttle.record_failure(ip_key)
            await self.audit.record(
                "login_failed",
                user_id=user.id if user else None,
                details={"username": name[:64]},
                ip_address=ip_address,
            )
            await self.session.commit()  # keep the audit row even though we raise next
            raise AuthenticationError("Invalid username or password.")

        self.throttle.reset(user_key)
        if password_needs_rehash(user.password_hash):
            await self.users.set_password_hash(user, await _hash(password))
        result = await self._start_session(user, ip_address, user_agent)
        await self.audit.record("login_succeeded", user_id=user.id, ip_address=ip_address)
        await self.session.commit()
        return result

    async def authenticate_token(self, token: str) -> AuthContext | None:
        """The context for a valid token, or None. Never raises for bad tokens."""
        if not token_is_plausible(token):
            return None
        found = await self.sessions.find_active(hash_token(token), utcnow())
        if found is None:
            return None
        auth_session, user = found
        if utcnow() - auth_session.last_seen_at > timedelta(seconds=LAST_SEEN_UPDATE_SECONDS):
            await self.sessions.touch(auth_session)  # at most one write a minute per login
            await self.session.commit()
        return AuthContext(user=user, auth_session=auth_session)

    async def logout(self, context: AuthContext, *, ip_address: str | None = None) -> None:
        await self.sessions.revoke(context.auth_session)
        await self.audit.record("logout", user_id=context.user.id, ip_address=ip_address)
        await self.session.commit()

    async def logout_everywhere(
        self, context: AuthContext, *, ip_address: str | None = None
    ) -> None:
        await self.sessions.revoke_all_for_user(context.user.id)
        await self.audit.record("logout_all", user_id=context.user.id, ip_address=ip_address)
        await self.session.commit()

    async def change_password(
        self,
        context: AuthContext,
        current_password: str,
        new_password: str,
        *,
        ip_address: str | None = None,
    ) -> None:
        user = context.user
        key = f"password:{user.id}"
        self.throttle.check(key)
        if not await _verify(user.password_hash, current_password):
            self.throttle.record_failure(key)
            await self.audit.record(
                "password_change_failed", user_id=user.id, ip_address=ip_address
            )
            await self.session.commit()
            raise InvalidInputError("The current password is incorrect.")
        self.throttle.reset(key)
        validate_password(new_password, user.username)
        if new_password == current_password:
            raise InvalidInputError("The new password must be different from the current one.")
        await self.users.set_password_hash(user, await _hash(new_password))
        # Anyone else who had this account open (or stole a token) is signed out.
        await self.sessions.revoke_all_for_user(user.id, except_id=context.auth_session.id)
        await self.audit.record("password_changed", user_id=user.id, ip_address=ip_address)
        await self.session.commit()

    async def _start_session(
        self, user: User, ip_address: str | None, user_agent: str | None
    ) -> AuthResult:
        now = utcnow()
        token = generate_token()
        auth_session = await self.sessions.create(
            user.id,
            hash_token(token),
            now + timedelta(minutes=self.settings.session_expiry_minutes),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        await self.users.record_login(user)
        await self.sessions.delete_stale(now - STALE_AFTER)
        return AuthResult(token=token, auth_session=auth_session, user=user)
