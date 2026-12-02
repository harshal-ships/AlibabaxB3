from dataclasses import dataclass, field
from typing import Any

USER_MESSAGE = "user.message"
AGENT_MESSAGE = "agent.message"
SESSION_STATUS_RUNNING = "session.status_running"
SESSION_STATUS_IDLE = "session.status_idle"
AGENT_TOOL_USE = "agent.tool_use"
AGENT_TOOL_RESULT = "agent.tool_result"
AGENT_MCP_TOOL_USE = "agent.mcp_tool_use"
AGENT_MCP_TOOL_RESULT = "agent.mcp_tool_result"
AGENT_CUSTOM_TOOL_USE = "agent.custom_tool_use"
USER_CUSTOM_TOOL_RESULT = "user.custom_tool_result"
USER_TOOL_CONFIRMATION = "user.tool_confirmation"
SPAN_MODEL_REQUEST_END = "span.model_request_end"
SESSION_USAGE = "session.usage"


@dataclass(frozen=True)
class Event:
    id: str
    type: str
    session_id: str
    processed_at: str
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def stop_reason_type(self) -> str | None:
        return self.data.get("stop_reason", {}).get("type")