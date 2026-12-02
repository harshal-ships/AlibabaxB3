"""Business MCP service: Streamable HTTP, caller-scoped tools (M3).

Pilot (§13): ONE Streamable HTTP MCP service registered in the Template's
mcp_servers, reachable both mounted inside the main app and standalone
(python -m b3_backend.mcp_bridge). Qoder authenticates with the Vault's
static_bearer token (§06): a Workspace Vault credential (Administrator
SAT-created, shared service scope) or an Identity Vault credential
(Identity SAT-created, bound to one end user).

Scoping rule: identity credentials are bound to their external_id — a
mismatching customer_id argument is rejected; workspace credentials MUST
name customer_id explicitly. The binding comes from the authenticated
context (get_access_token claims), never from tool arguments alone.
"""

from typing import Any

from mcp.server.auth.middleware.auth_context import AuthContextMiddleware, get_access_token
from mcp.server.mcpserver import MCPServer  # mcp>=2.3.0 (v1 FastMCP import removed)
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from starlette.types import ASGIApp

from b3_backend.mcp_bridge.auth import McpAuthASGI, TokenRegistry
from b3_backend.tools.business import BusinessClient, BusinessError, PermissionDeniedError


def _scoped_customer(customer_id: str | None) -> str:
    """Resolve the effective customer from the authenticated caller scope."""
    access = get_access_token()
    if access is None:
        raise ToolError("unauthenticated caller")
    claims = access.claims or {}
    if claims.get("kind") == "identity":
        bound = claims.get("external_id")
        if not isinstance(bound, str) or not bound:
            raise ToolError("identity credential has no bound customer")
        if customer_id is not None and customer_id != bound:
            raise ToolError("customer_id does not match the authenticated identity")
        return bound
    # workspace (shared service) scope: no implicit caller, name it explicitly.
    if not customer_id:
        raise ToolError("customer_id is required for workspace-scoped calls")
    return customer_id


def build_server(business: BusinessClient) -> MCPServer:
    server = MCPServer("b3-business-tools")

    @server.tool(
        description=(
            "Look up one order by id for the calling customer. Identity "
            "credentials are bound to their customer; workspace credentials "
            "must pass customer_id explicitly."
        )
    )
    async def lookup_order(order_id: str, customer_id: str | None = None) -> dict[str, Any]:
        caller = _scoped_customer(customer_id)
        try:
            return await business.lookup_order(caller, order_id)
        except PermissionDeniedError as exc:
            raise ToolError(f"permission_denied: {exc}") from exc
        except BusinessError as exc:
            raise ToolError(str(exc)) from exc

    @server.tool(
        description=(
            "Search the permissioned knowledge base for the calling customer "
            "(§10 retrieval extension). Same caller scoping as lookup_order."
        )
    )
    async def search_kb(query: str, customer_id: str | None = None) -> dict[str, Any]:
        caller = _scoped_customer(customer_id)
        try:
            return await business.search_kb(caller, query)
        except PermissionDeniedError as exc:
            raise ToolError(f"permission_denied: {exc}") from exc
        except BusinessError as exc:
            raise ToolError(str(exc)) from exc

    return server


def build_mcp_app(
    server: MCPServer,
    registry: TokenRegistry,
    *,
    path: str = "/",
    allowed_hosts: list[str] | None = None,
) -> ASGIApp:
    """Bearer-guarded Streamable HTTP app, ready to Mount at mcp_mount_path.

    The mounting app MUST run server.session_manager.run() in its lifespan:
    Starlette Mount skips the sub-app's lifespan.
    """
    security: TransportSecuritySettings | None = None
    if allowed_hosts:
        security = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=allowed_hosts,
            allowed_origins=[
                f"{scheme}://{host}" for host in allowed_hosts for scheme in ("http", "https")
            ],
        )
    app = server.streamable_http_app(
        streamable_http_path=path,
        # Stateless: each request runs the server in a task spawned under the
        # request context, so the caller contextvar reaches the tool call.
        stateless_http=True,
        json_response=True,
        transport_security=security,
    )
    # The SDK only wires AuthContextMiddleware for its own OAuth stack; our
    # bearer layer sets scope["user"], so add the middleware explicitly to
    # expose it to tools via get_access_token().
    return McpAuthASGI(AuthContextMiddleware(app), registry)