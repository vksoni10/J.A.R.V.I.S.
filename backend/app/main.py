"""Creates the FastAPI application. Start it with:  uvicorn app.main:create_app --factory"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app import __version__
from app.agents.checkpointer import open_checkpointer
from app.agents.graph import Orchestrator
from app.agents.state import AgentRegistry
from app.agents.supervisor import Supervisor
from app.api import (
    agents,
    approvals,
    auth,
    automation,
    chat,
    data_portability,
    documents,
    feedback,
    graph,
    knowledge,
    memory,
    models,
    personas,
    plugins,
    research,
    step28,
    system,
    tasks,
    voice,
    watch_folders,
)
from app.api.ws import ConnectionManager
from app.config import BACKEND_DIR, LOOPBACK_HOSTS, Settings, get_settings, runtime_directories
from app.database.database import Database
from app.database.migrations import head_revision
from app.exceptions import build_error_response, register_exception_handlers
from app.llm.model_manager import ModelManager
from app.llm.ollama_client import OllamaClient
from app.monitoring.logger import reset_request_id, set_request_id, setup_logging
from app.monitoring.resource_guard import ResourceGuard
from app.security.rate_limit import LoginThrottle
from app.security.tickets import TicketStore
from app.services.chat_service import ChatService
from app.services.data_portability_service import DataPortabilityService
from app.services.document_service import DocumentService
from app.services.knowledge_graph import KnowledgeGraphService
from app.services.plugin_service import PluginService
from app.services.scheduler_service import ReminderScheduler
from app.services.suggestion_service import SuggestionService
from app.services.task_service import TaskService
from app.services.watch_folder_service import WatchFolderService
from app.tools.filesystem import build_tool_registry
from app.tools.mcp_bridge import MCPToolBridge
from app.voice import VoiceService

logger = logging.getLogger(__name__)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


async def request_context_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Give each request an ID, log it, add security headers, and catch crashes."""
    request_id = uuid.uuid4().hex[:12]
    token = set_request_id(request_id)
    started = time.perf_counter()
    try:
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Unhandled error during %s %s", request.method, request.url.path)
            response = build_error_response(
                500, "internal_error", "An internal error occurred.", request_id=request_id
            )
        elapsed_ms = (time.perf_counter() - started) * 1000
        # Log the path only: query strings can carry tokens.
        logger.info(
            "%s %s -> %d (%.1f ms)",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        response.headers["X-Request-ID"] = request_id
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response
    finally:
        reset_request_id(token)


def _log_startup_summary(settings: Settings) -> None:
    logger.info(
        "Starting %s backend v%s (env=%s) on %s:%d",
        settings.app_name,
        __version__,
        settings.app_env,
        settings.backend_host,
        settings.backend_port,
    )
    if not settings.require_approval_for_sensitive_actions:
        logger.warning(
            "REQUIRE_APPROVAL_FOR_SENSITIVE_ACTIONS is false: sensitive actions will not ask first"
        )
    if settings.backend_host not in LOOPBACK_HOSTS:
        logger.warning("Backend is bound to a non-local address (%s)", settings.backend_host)


async def _check_database(db: Database) -> None:
    """Report database problems at startup without crashing; /health/ready shows them too."""
    if not await db.ping():
        logger.error("The database is not reachable")
        return
    current, head = await db.schema_version(), head_revision()
    if current != head:
        logger.warning(
            "Database schema is out of date (current=%s, latest=%s). Run: python scripts/migrate.py",
            current,
            head,
        )
    else:
        logger.info("Database is ready (schema %s)", current)


async def _open_checkpoints(
    stack: AsyncExitStack, settings: Settings, orchestrator: Orchestrator
) -> None:
    """Start saving agent progress to disk. A problem here must not stop JARVIS starting."""
    path = settings.resolve_path(settings.checkpoint_database)
    try:
        saver = await stack.enter_async_context(open_checkpointer(path))
    except Exception:
        logger.warning(
            "Could not open the checkpoint database; continuing without it", exc_info=True
        )
        return
    orchestrator.attach_checkpointer(saver)
    logger.info("Agent progress is saved to %s", path)


async def _check_llm(manager: ModelManager) -> None:
    """Report model problems at startup without crashing; chat just reports them when used."""
    status = await manager.status()
    if not status.available:
        logger.warning(
            "Ollama is not reachable; chat will not work until it is started (ollama serve)"
        )
    elif not status.current_installed:
        logger.warning(
            "Model %s is not installed. Run: ollama pull %s", status.current, status.current
        )
    else:
        logger.info("Ollama %s is ready (model %s)", status.version, status.current)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(
        settings.log_level,
        BACKEND_DIR / "logs" if settings.log_to_file else None,
    )

    db = Database.from_settings(settings)

    llm_client = OllamaClient(
        settings.ollama_base_url,
        connect_timeout=settings.request_timeout_seconds,
        read_timeout=settings.llm_read_timeout_seconds,
    )
    resource_guard = ResourceGuard(settings.ram_warn_threshold_percent)
    model_manager = ModelManager(
        llm_client,
        db,
        default_model=settings.ollama_model,
        keep_alive=f"{settings.model_idle_unload_minutes}m",
        resource_guard=resource_guard,
        enforce_resource_guard=settings.app_env != "test",
    )

    tools = build_tool_registry(settings)
    mcp_tools = MCPToolBridge(tools)
    task_service = TaskService(db)
    suggestion_service = SuggestionService(db, settings)
    document_service = DocumentService(db, settings)
    knowledge_graph_service = KnowledgeGraphService(db, settings, model_manager, document_service)
    watch_folder_service = WatchFolderService(
        db, settings, document_service, knowledge_graph_service, suggestion_service
    )
    plugin_service = PluginService(db, settings)
    data_portability_service = DataPortabilityService(
        db, settings, document_service, knowledge_graph_service, watch_folder_service
    )
    reminder_scheduler = ReminderScheduler(task_service)
    registry = AgentRegistry()
    supervisor = Supervisor(
        backend=model_manager,
        confidence_threshold=settings.router_confidence_threshold,
        model=settings.router_model or None,
        # Asking the model only helps once there is more than one agent to choose between.
        llm_enabled=lambda: settings.router_use_llm and registry.has_alternatives(),
    )
    orchestrator = Orchestrator(
        supervisor, registry, planner_backend=model_manager, tool_names=set(tools.names())
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        for directory in runtime_directories(settings):
            directory.mkdir(parents=True, exist_ok=True)
        _log_startup_summary(settings)
        await _check_database(db)
        if settings.app_env != "test":  # tests must never depend on a real Ollama
            await _check_llm(model_manager)
        if settings.app_env != "test":
            await reminder_scheduler.start()
        await watch_folder_service.start()
        async with AsyncExitStack() as stack:
            if settings.enable_agent_checkpoints and settings.app_env != "test":
                await _open_checkpoints(stack, settings, orchestrator)
            yield
        await llm_client.aclose()
        await watch_folder_service.stop()
        reminder_scheduler.stop()
        await db.dispose()
        logger.info("%s backend stopped", settings.app_name)

    app = FastAPI(
        title=f"{settings.app_name} API",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
    )
    app.state.settings = settings
    app.state.db = db
    app.state.llm = llm_client
    app.state.models = model_manager
    app.state.resources = resource_guard
    app.state.registry = registry
    app.state.tools = tools
    app.state.mcp_tools = mcp_tools
    app.state.tasks = task_service
    app.state.suggestions = suggestion_service
    app.state.orchestrator = orchestrator
    app.state.voice = VoiceService(settings)
    app.state.documents = document_service
    app.state.knowledge_graph = knowledge_graph_service
    app.state.watch_folders = watch_folder_service
    app.state.plugins = plugin_service
    app.state.data_portability = data_portability_service
    app.state.chat = ChatService(
        db, model_manager, settings, orchestrator, app.state.documents, task_service
    )
    app.state.connections = ConnectionManager(max_per_user=settings.ws_max_connections_per_user)
    app.state.login_throttle = LoginThrottle(
        max_failures=settings.login_max_failures,
        window_seconds=settings.login_lockout_minutes * 60,
    )
    app.state.ws_tickets = TicketStore()

    # Middleware added last runs first: host check -> CORS -> request context.
    app.add_middleware(BaseHTTPMiddleware, dispatch=request_context_middleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    register_exception_handlers(app)
    app.include_router(system.router)
    app.include_router(step28.router)
    app.include_router(auth.router)
    app.include_router(models.router)
    app.include_router(approvals.router)
    app.include_router(data_portability.router)
    app.include_router(plugins.router)
    app.include_router(agents.router)
    app.include_router(automation.router)
    app.include_router(chat.router)
    app.include_router(feedback.router)
    app.include_router(knowledge.router)
    app.include_router(graph.router)
    app.include_router(personas.router)
    app.include_router(voice.router)
    app.include_router(documents.router)
    app.include_router(memory.router)
    app.include_router(research.router)
    app.include_router(tasks.router)
    app.include_router(watch_folders.router)
    app.include_router(voice.ws_router)
    app.include_router(chat.ws_router)
    return app
