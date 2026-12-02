---
kind: external_dependency
name: AgentDuet — B3Networks telecom access layer
slug: agentduet
category: external_dependency
category_hints:
    - vendor_identity
    - framework_behavior
scope:
    - '**'
source_files:
    - B3Networks Qoder Integration Architecture.html
---

### Identity
B3Networks' existing telecom layer providing virtual numbers (Telkomsel), voice, messaging (WhatsApp) and session/connection management.

### Role
Unchanged by the migration. The Backend Server contains an AgentDuet SDK Adapter that receives inbound sessions, delivers text replies back through AgentDuet, relays call audio between AgentDuet and Qoder's Realtime API, and exposes AgentDuet session actions (message delivery, session start, call end) as custom tools callable by the agent.

### Integration shape
- Inbound messages arrive via AgentDuet → Backend Server maps channel conversation to a Qoder Session.
- Outbound replies are sent through the AgentDuet SDK.
- Voice calls are bridged: PCM16 audio relayed between AgentDuet and Qoder Realtime WSS.
- Existing MCP servers running over stdio can be kept in the Backend Server as custom tools or republished as Streamable HTTP endpoints consumed via Qoder's MCP Connector.