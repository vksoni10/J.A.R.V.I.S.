"""Authentication routes: register, log in, log out, who am I."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from app.database.schemas import (
    AuthStatus,
    ChangePasswordRequest,
    LoginRequest,
    PermissionsResponse,
    RegisterRequest,
    TokenResponse,
    UserRead,
    WsTicketResponse,
)
from app.dependencies import AuthServiceDep, CurrentAuth, get_ticket_store
from app.security.authorization import permissions_for
from app.services.auth_service import AuthResult

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _client_info(request: Request) -> tuple[str | None, str | None]:
    # We deliberately ignore X-Forwarded-For: JARVIS has no proxy in front, so that header
    # would be attacker-controlled.
    ip = request.client.host if request.client else None
    return ip, request.headers.get("user-agent")


def _token_response(result: AuthResult, response: Response) -> TokenResponse:
    response.headers["Cache-Control"] = "no-store"  # tokens must never be cached
    return TokenResponse(
        token=result.token,
        expires_at=result.auth_session.expires_at,
        user=UserRead.model_validate(result.user),
    )


@router.get("/status", response_model=AuthStatus, summary="Is there an account yet?")
async def auth_status(service: AuthServiceDep) -> AuthStatus:
    has_users, registration_open = await service.status()
    return AuthStatus(has_users=has_users, registration_open=registration_open)


@router.post(
    "/register", response_model=TokenResponse, status_code=201, summary="Create an account"
)
async def register(
    body: RegisterRequest, request: Request, response: Response, service: AuthServiceDep
) -> TokenResponse:
    ip, agent = _client_info(request)
    result = await service.register(body.username, body.password, ip_address=ip, user_agent=agent)
    return _token_response(result, response)


@router.post("/login", response_model=TokenResponse, summary="Log in")
async def login(
    body: LoginRequest, request: Request, response: Response, service: AuthServiceDep
) -> TokenResponse:
    ip, agent = _client_info(request)
    result = await service.login(body.username, body.password, ip_address=ip, user_agent=agent)
    return _token_response(result, response)


@router.post("/logout", status_code=204, response_class=Response, summary="Log out this device")
async def logout(context: CurrentAuth, request: Request, service: AuthServiceDep) -> Response:
    await service.logout(context, ip_address=_client_info(request)[0])
    return Response(status_code=204)


@router.post("/logout-all", status_code=204, response_class=Response, summary="Log out everywhere")
async def logout_all(context: CurrentAuth, request: Request, service: AuthServiceDep) -> Response:
    await service.logout_everywhere(context, ip_address=_client_info(request)[0])
    return Response(status_code=204)


@router.get("/me", response_model=UserRead, summary="The signed-in user")
async def me(context: CurrentAuth) -> UserRead:
    return UserRead.model_validate(context.user)


@router.get("/permissions", response_model=PermissionsResponse, summary="What may I do?")
async def permissions(context: CurrentAuth) -> PermissionsResponse:
    return PermissionsResponse(
        role=context.user.role, permissions=sorted(permissions_for(context.user.role))
    )


@router.post(
    "/change-password", status_code=204, response_class=Response, summary="Change password"
)
async def change_password(
    body: ChangePasswordRequest, context: CurrentAuth, request: Request, service: AuthServiceDep
) -> Response:
    await service.change_password(
        context, body.current_password, body.new_password, ip_address=_client_info(request)[0]
    )
    return Response(status_code=204)


@router.post("/ws-ticket", response_model=WsTicketResponse, summary="Ticket for a WebSocket login")
async def ws_ticket(context: CurrentAuth, request: Request, response: Response) -> WsTicketResponse:
    store = get_ticket_store(request)
    response.headers["Cache-Control"] = "no-store"
    ticket = store.issue(context.user.id, context.auth_session.id)
    return WsTicketResponse(ticket=ticket, expires_in_seconds=int(store.ttl_seconds))
