"""Composition root: one process, one TaskGroup, one shutdown path (fix #4).

app.run owns SIGINT/SIGTERM; neither uvicorn nor agentduet installs handlers
(run_forever(install_signal_handlers=False), _Server.install_signal_handlers
is a no-op). Shutdown order: stop HTTP intake, disconnect AgentDuet (wakes
run_forever), let in-flight handler tasks finish, dispose the engine.
"""

import asyncio
import logging
import signal
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import Depends, FastAPI, Response
from fastapi.responses import JSONResponse
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from starlette.types import ASGIApp

from b3_backend.admin.client import AdminClient
from b3_backend.admin.lifecycle import IdentityLifecycle
from b3_backend.config import Settings, get_settings
from b3_backend.forward.client import ForwardClient
from b3_backend.forward.turn import TurnService
from b3_backend.http_api.admin import build_admin_router
from b3_backend.http_api.auth import require_bearer
from b3_backend.mcp_bridge.auth import registry_from_settings
from b3_backend.mcp_bridge.server import build_mcp_app, build_server
from b3_backend.obs.logging import configure_logging
from b3_backend.obs.metrics import REGISTRY
from b3_backend.obs.middleware import ObservabilityMiddleware
from b3_backend.secrets.env import EnvSecretsProvider
from b3_backend.store.db import build_engine, build_sessionmaker
from b3_backend.store.repos import CursorRepo, DedupRepo, LedgerRepo, MappingRepo, OutboxRepo
from b3_backend.telecom.adapter import TelecomAdapter
from b3_backend.tokens.manager import SA_KEY_SECRET, TokenManager
from b3_backend.tools.business import BusinessClient
from b3_backend.usage.reconcile import UsageReconciler
from b3_backend.usage.recorder import UsageRecorder
from b3_backend.voice.call_relay import VoiceCallService

logger = logging.getLogger(__name__)


def build_app(
    *,
    mcp: ASGIApp | None = None,
    mcp_path: str = "/mcp",
    mcp_session_manager: StreamableHTTPSessionManager | None = None,
    ready_check: Callable[[], Awaitable[bool]] | None = None,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Mount skips the MCP sub-app lifespan; run its session manager here.
        if mcp_session_manager is not None:
            async with mcp_session_manager.run():
                yield
        else:
            yield

    app = FastAPI(title="b3-qoder-backend", version="0.1.0", lifespan=lifespan)
    app.add_middleware(ObservabilityMiddleware)

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        """Liveness: the process is up (no dependency checks)."""
        return {"status": "ok"}

    @app.get("/readyz")
    async def readyz() -> Response:
        """Readiness: dependencies answer; 503 drains traffic without a restart."""
        if ready_check is not None and not await ready_check():
            return JSONResponse({"status": "not_ready"}, status_code=503)
        return JSONResponse({"status": "ready"})

    @app.get("/metrics")
    async def metrics() -> Response:
        return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

    if mcp is not None:
        app.mount(mcp_path, mcp)
    return app


class _Server(uvicorn.Server):
    """uvicorn must not install signal handlers; app.run owns them."""

    def install_signal_handlers(self) -> None:
        pass


async def run(settings: Settings | None = None) -> None:
    settings = settings if settings is not None else get_settings()
    configure_logging(settings.log_level, json=settings.log_format == "json")
    engine = build_engine(settings)
    sessions = build_sessionmaker(engine)
    dedup = DedupRepo(sessions, stale_seconds=settings.dedup_processing_stale_seconds)
    recovered = await dedup.reset_processing()
    logger.info("startup: cleared %d processing leases from previous run", recovered)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    overrides: dict[str, str] = {}
    if settings.qoder_sa_key is not None:
        overrides[SA_KEY_SECRET] = settings.qoder_sa_key.get_secret_value()

    servers: list[_Server] = []

    # One httpx client shared by the admin API and the AgentDuet->Forward path.
    async with httpx.AsyncClient() as http:
        tokens = TokenManager(http, EnvSecretsProvider(overrides), settings, sessions)
        mapping = MappingRepo(sessions)
        admin = AdminClient(http, tokens, mapping, settings.qoder_api_base_url)
        forward = ForwardClient(
            http,
            tokens.identity_sat,
            settings.qoder_api_base_url,
            on_auth_error=tokens.invalidate,
            sse_read_timeout=settings.forward_sse_read_timeout_seconds,
        )
        business = (
            BusinessClient(
                http,
                settings.b3_business_api_base_url,
                token=(
                    settings.b3_business_api_token.get_secret_value()
                    if settings.b3_business_api_token is not None
                    else None
                ),
            )
            if settings.b3_business_api_base_url
            else None
        )
        # Business MCP (§13 pilot): mounted only when the business API is set.
        mcp_app: ASGIApp | None = None
        mcp_manager: StreamableHTTPSessionManager | None = None
        if business is not None:
            mcp_server = build_server(business)
            mcp_app = build_mcp_app(
                mcp_server,
                registry_from_settings(settings),
                allowed_hosts=settings.mcp_allowed_hosts,
            )
            mcp_manager = mcp_server.session_manager
        # M5: usage ledger + hourly reconciliation, identity lifecycle.
        ledger = LedgerRepo(sessions)
        recorder = UsageRecorder(ledger)
        reconciler = UsageReconciler(
            admin,
            ledger,
            mapping,
            dedup,
            settings,
            catchup_hours=settings.usage_reconcile_catchup_hours,
        )
        lifecycle = IdentityLifecycle(admin, mapping, tokens)
        turn = TurnService(
            admin,
            forward,
            mapping,
            dedup,
            CursorRepo(sessions),
            settings,
            business=business,
            outbox=OutboxRepo(sessions),
            usage=recorder,
        )
        voice = VoiceCallService(admin, forward, settings, tokens.identity_sat)
        telecom = TelecomAdapter(settings, turn=turn, dedup=dedup, voice=voice)

        async def _ready() -> bool:
            try:
                async with engine.connect() as conn:
                    await conn.execute(text("SELECT 1"))
            except Exception:  # noqa: BLE001 - readiness reports, never raises
                return False
            return True

        async def _serve_http() -> None:
            try:
                api = build_app(
                    mcp=mcp_app,
                    mcp_path=settings.mcp_mount_path,
                    mcp_session_manager=mcp_manager,
                    ready_check=_ready,
                )
                api.include_router(
                    build_admin_router(
                        admin, settings, forward, lifecycle=lifecycle, reconciler=reconciler
                    ),
                    dependencies=[Depends(require_bearer)],
                )
                server = _Server(
                    uvicorn.Config(api, host=settings.http_host, port=settings.http_port)
                )
                servers.append(server)
                if stop.is_set():  # signal arrived before the server existed
                    server.should_exit = True
                await server.serve()
            finally:
                stop.set()  # HTTP exiting for any reason also unwinds the watcher

        async def _watch_shutdown() -> None:
            await stop.wait()
            logger.info("shutdown: stopping HTTP intake and AgentDuet link")
            for server in servers:
                server.should_exit = True
            await telecom.shutdown()

        try:
            async with asyncio.TaskGroup() as tg:
                tg.create_task(_serve_http(), name="http")
                tg.create_task(telecom.run(tg), name="telecom")
                tg.create_task(_watch_shutdown(), name="shutdown-watch")
                if settings.usage_reconcile_enabled:
                    tg.create_task(reconciler.run(stop), name="usage-reconcile")
        finally:
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.remove_signal_handler(sig)
    await engine.dispose()