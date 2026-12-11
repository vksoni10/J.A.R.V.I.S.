"""Shared FastAPI dependencies: settings, database sessions and "who is calling?"."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.database.database import Database
from app.exceptions import AuthenticationError, PermissionDeniedError
from app.llm.model_manager import ModelManager
from app.security.authorization import has_permission
from app.security.rate_limit import LoginThrottle
from app.security.tickets import TicketStore
from app.services.auth_service import AuthContext, AuthService
from app.services.chat_service import ChatService


def get_app_settings(request: Request) -> Settings:
    """The settings object the running app was created with."""
    settings: Settings = request.app.state.settings
    return settings


def get_db(request: Request) -> Database:
    db: Database = request.app.state.db
    return db


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """One database session per request. Changes are saved only if the code commits;
    anything uncommitted is discarded when the request ends, even after an error."""
    async with get_db(request).session() as session:
        yield session


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_login_throttle(request: Request) -> LoginThrottle:
    throttle: LoginThrottle = request.app.state.login_throttle
    return throttle


def get_ticket_store(request: Request) -> TicketStore:
    tickets: TicketStore = request.app.state.ws_tickets
    return tickets


def get_auth_service(request: Request, session: SessionDep, settings: SettingsDep) -> AuthService:
    return AuthService(session, settings, get_login_throttle(request))


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def get_model_manager(request: Request) -> ModelManager:
    manager: ModelManager = request.app.state.models
    return manager


ModelManagerDep = Annotated[ModelManager, Depends(get_model_manager)]


def get_chat_service(request: Request) -> ChatService:
    service: ChatService = request.app.state.chat
    return service


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]

# Adds the "Authorize" button to the interactive API docs and reads the Authorization header.
bearer_scheme = HTTPBearer(auto_error=False, description="Session token from /api/auth/login")


async def get_auth_context(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    service: AuthServiceDep,
) -> AuthContext:
    """Protects a route: use `ctx: CurrentAuth` and the route requires a valid login."""
    if credentials is None:
        raise AuthenticationError("Authentication is required.")
    context = await service.authenticate_token(credentials.credentials)
    if context is None:
        raise AuthenticationError("Your session is invalid or has expired.")
    return context


CurrentAuth = Annotated[AuthContext, Depends(get_auth_context)]


def require_permission(permission: str) -> Callable[..., Awaitable[AuthContext]]:
    """Protects a route by permission: `ctx: Annotated[AuthContext, Depends(require_permission(...))]`."""

    async def checker(context: CurrentAuth) -> AuthContext:
        if not has_permission(context.user.role, permission):
            raise PermissionDeniedError(
                f"Your account does not have the '{permission}' permission."
            )
        return context

    return checker
