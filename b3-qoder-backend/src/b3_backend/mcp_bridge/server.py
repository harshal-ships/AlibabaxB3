from mcp.server.mcpserver import MCPServer  # mcp>=2.3.0 (v1 FastMCP import removed)


def build_server() -> MCPServer:
    """Business tools for the agent's mcp_servers config (Streamable HTTP at /mcp).

    Tools to implement: lookup_customer, get_usage, list_sessions, send_message.
    Identity binding comes from the authenticated context (per-Identity token),
    never from tool arguments alone.
    """
    server = MCPServer("b3-business-tools")
    # @server.tool() registrations go here
    return server