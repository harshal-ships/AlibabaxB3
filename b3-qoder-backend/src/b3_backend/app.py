"""Composition root: one process, one TaskGroup, one shutdown path (fix #4).

app.run owns SIGINT/SIGTERM; neither uvicorn nor agentduet installs handlers
(run_forever(install_signal_handlers=False), _Server.install_signal_handlers
is a no-op). Shutdown order: stop HTTP intake, disconnect AgentDuet (wakes
run_forever), let in-flight handler tasks finish, dispose the engine.
"""

import asyncio
import logging
import signal

import httpx
import uvicorn
from fastapi import Depends, FastAPI

from b3_backend.admin.client import AdminClient
from b3_backend.config import Settings, get_settings
from b3_backend.forward.client import ForwardClient
from b3_backend.forward.turn import TurnService
from b3_backend.http_api.admin import build_admin_router
from b3_backend.http_api.auth import require_bearer
from b3_backend.secrets.env import EnvSecretsProvider
from b3_backend.store.db import build_engine, build_sessionmaker
from b3_backend.store.repos import CursorRepo, DedupRepo, MappingRepo
from b3_backend.telecom.adapter import TelecomAdapter
from b3_backend.tokens.manager import SA_KEY_SECRET, TokenManager

logger = logging.getLogger(__name__)


def build_app() -> FastAPI:
    app = FastAPI(title="b3-qoder-backend", version="0.1.0")

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    # M0+: /admin/* routers with Depends(require_bearer); /mcp mount.
    return app


class _Server(uvicorn.Server):
    """uvicorn must not install signal handlers; app.run owns them."""

    def install_signal_handlers(self) -> None:
        pass


async def run(settings: Settings | None = None) -> None:
    settings = settings if settings is not None else get_settings()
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
        )
        turn = TurnService(admin, forward, mapping, dedup, CursorRepo(sessions), settings)
        telecom = TelecomAdapter(settings, turn=turn, dedup=dedup)

        async def _serve_http() -> None:
            try:
                api = build_app()
                api.include_router(
                    build_admin_router(admin, settings),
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
                # M5: usage reconciliation job.
        finally:
            for sig in (signal.SIGINT, signal.SIGTERM):
                loop.remove_signal_handler(sig)
    await engine.dispose()