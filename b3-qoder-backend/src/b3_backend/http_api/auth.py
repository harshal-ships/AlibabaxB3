import hmac

from fastapi import Header, HTTPException
from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from b3_backend.config import get_settings


def _authorized(authorization: str) -> bool:
    expected = get_settings().admin_api_token.get_secret_value()
    scheme, _, token = authorization.partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(
        token.encode("utf-8"), expected.encode("utf-8")
    )


async def require_bearer(authorization: str = Header(default="")) -> None:
    """Locked fix #4: explicit Bearer auth on /admin/* route dependencies.

    Constant-time compare; no default token (Settings rejects missing/short).
    """
    if not _authorized(authorization):
        raise HTTPException(status_code=401, detail="unauthorized")


class BearerAuthASGI:
    """Same guard for mounted sub-apps (e.g. /mcp): Mount bypasses route
    dependencies, so auth must wrap the ASGI app itself."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            if not _authorized(headers.get("authorization", "")):
                response = PlainTextResponse("unauthorized", status_code=401)
                await response(scope, receive, send)
                return
        await self._app(scope, receive, send)