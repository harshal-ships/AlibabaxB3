"""Standalone MCP entrypoint: python -m b3_backend.mcp_bridge.

Default deployment mounts the same server inside the main app at /mcp;
this entrypoint runs it alone for split deployments. Same scoping rules:
Workspace vs Identity Vault bearer tokens resolve the caller (§06/§13).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import uvicorn
from fastapi import FastAPI

from b3_backend.config import get_settings
from b3_backend.mcp_bridge.auth import registry_from_settings
from b3_backend.mcp_bridge.server import build_mcp_app, build_server
from b3_backend.tools.business import BusinessClient


def main() -> None:
    settings = get_settings()
    business_base_url = settings.b3_business_api_base_url
    if not business_base_url:
        raise SystemExit("B3_BUSINESS_API_BASE_URL must be set to run the MCP bridge")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient() as http:
            business = BusinessClient(
                http,
                business_base_url,
                token=(
                    settings.b3_business_api_token.get_secret_value()
                    if settings.b3_business_api_token is not None
                    else None
                ),
            )
            server = build_server(business)
            app.mount(
                settings.mcp_mount_path,
                build_mcp_app(
                    server,
                    registry_from_settings(settings),
                    allowed_hosts=settings.mcp_allowed_hosts,
                ),
            )
            # Mount skips the sub-app lifespan: run the session manager here.
            async with server.session_manager.run():
                yield

    uvicorn.run(
        FastAPI(lifespan=lifespan), host=settings.http_host, port=settings.http_port
    )


if __name__ == "__main__":
    main()