"""Standalone MCP entrypoint: python -m b3_backend.mcp_bridge.

Default deployment mounts the same server inside the main app at /mcp;
this entrypoint runs it alone for split deployments.
"""

import uvicorn

from b3_backend.config import get_settings
from b3_backend.http_api.auth import BearerAuthASGI
from b3_backend.mcp_bridge.server import build_server


def main() -> None:
    from fastapi import FastAPI

    settings = get_settings()
    app = FastAPI()
    server = build_server()
    # Mount bypasses route dependencies: wrap the ASGI app with the guard.
    app.mount(settings.mcp_mount_path, BearerAuthASGI(server.streamable_http_app()))
    uvicorn.run(app, host=settings.http_host, port=settings.http_port)


if __name__ == "__main__":
    main()