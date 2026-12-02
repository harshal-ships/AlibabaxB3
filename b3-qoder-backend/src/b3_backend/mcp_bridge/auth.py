"""MCP bearer auth: Workspace vs Identity Vault credentials (M3).

Pilot item (§13): one Streamable HTTP MCP service with one credential in a
Workspace Vault (Administrator SAT-created, shared service credential) and
one in an Identity Vault (Identity SAT-created, per end user). Qoder sends
the Vault's static_bearer token as Authorization: Bearer <token>; this layer
resolves it to a caller scope:

- workspace token -> service scope: tools MUST name customer_id explicitly.
- identity token  -> caller scope: customer_id is bound to the token's
  external_id; a mismatching argument is rejected. Identity binding comes
  from the authenticated context, never from tool arguments alone.

The resolved caller rides scope["user"] as mcp's AuthenticatedUser, so the
SDK's AuthContextMiddleware exposes it to tools via get_access_token().
"""

import hmac
from dataclasses import dataclass
from typing import Literal

from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken
from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from b3_backend.config import Settings


@dataclass(frozen=True)
class CallerScope:
    kind: Literal["workspace", "identity"]
    token: str
    external_id: str | None = None  # identity kind only


class TokenRegistry:
    """Static token -> scope map (pilot scale; constant-time comparison)."""

    def __init__(
        self,
        *,
        workspace_token: str | None = None,
        identity_tokens: dict[str, str] | None = None,
    ) -> None:
        self._workspace = workspace_token
        self._identities = dict(identity_tokens or {})

    def resolve(self, authorization: str) -> CallerScope | None:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            return None
        presented = token.encode("utf-8")
        matched: CallerScope | None = None
        if self._workspace is not None and hmac.compare_digest(
            presented, self._workspace.encode("utf-8")
        ):
            matched = CallerScope(kind="workspace", token=token)
        for registered, external_id in self._identities.items():
            if hmac.compare_digest(presented, registered.encode("utf-8")):
                matched = CallerScope(kind="identity", token=token, external_id=external_id)
        return matched


def registry_from_settings(settings: Settings) -> TokenRegistry:
    return TokenRegistry(
        workspace_token=(
            settings.mcp_workspace_token.get_secret_value()
            if settings.mcp_workspace_token is not None
            else None
        ),
        identity_tokens=settings.mcp_identity_tokens,
    )


class McpAuthASGI:
    """Bearer guard for the mounted/standalone MCP app (Mount bypasses route
    dependencies). No configured token -> everything 401s (safe default)."""

    def __init__(self, app: ASGIApp, registry: TokenRegistry) -> None:
        self._app = app
        self._registry = registry

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            caller = self._registry.resolve(headers.get("authorization", ""))
            if caller is None:
                response = PlainTextResponse("unauthorized", status_code=401)
                await response(scope, receive, send)
                return
            access = AccessToken(
                token=caller.token,
                client_id=caller.external_id or "workspace",
                scopes=[f"b3.{caller.kind}"],
                claims={"kind": caller.kind, "external_id": caller.external_id},
            )
            scope = dict(scope)
            scope["user"] = AuthenticatedUser(access)
        await self._app(scope, receive, send)