# Architecture Design

## Layered target architecture

Channels (WhatsApp, Telkomsel virtual numbers) → AgentDuet (telecom layer, unchanged) → **Backend Server** (B3Networks integration service) → Qoder Cloud Agents Forward API (managed agent runtime).

## Backend Server components

| Component | Responsibility |
|---|---|
| AgentDuet SDK Adapter | One `SessionManager` connection (`agentduet==1.1.0b13`); `@sm.on_incoming_message` / `@sm.on_incoming_call`; replies via `session.send_message(SendWAMessage(...))`; PCM16 audio relay between `Call` and Qoder Realtime |
| Identity & Session Mapper | `external_id` → `identity_id` (one Identity per end user, created on first contact); conversation → `sess_…` (new Session after a silence window) |
| Forward Client | Session creation, `POST /sessions/{id}/events`, SSE consumption with `Last-Event-ID` resume, retry 1/2/4 s ×3 with `Idempotency-Key` |
| Tool Handlers | Execute `agent.custom_tool_use` against B3 internal APIs and AgentDuet session actions; post `user.custom_tool_result` keyed by tool-call event ID (exactly-once) |
| Token Manager | SA Key from secrets store → Administrator SAT (`POST /api/v1/serviceToken/exchange`, ≤12 h) + per-Identity SAT (`POST /identities/{id}/service_account_tokens`, 1 s–12 h); cached in process memory |
| Admin Module | Template/Identity maintenance, usage readout |

## Qoder-side resources

Template (`tmpl_…`, shared baseline: model, system prompt, tools ≤128, MCP servers ≤20, Skills, files, Environment) + Identity Config (per-user override) compile into each Session's runtime config. Sessions (`sess_…`) hold multi-turn context; Memory Store persists across Sessions per Identity+Template; Realtime conversations (`conv_…`) are one per voice call.

## Authentication design

Long-lived SA Key stays in the secrets store; only short-lived SATs are used at runtime. Administrator SAT scopes `qca.access forward.access` (admin access — server-side only); Identity SAT is scoped to one end user's Sessions/config/Vaults and revocable via `auth_token_id`. Dev/staging/prod each use a separate Service Account bound to its own Workspace with a Credits quota. PATs (`pt-…`) for development only. Region-matched endpoints: `api.qoder.com` (business API) and `openapi.qoder.sh` (token exchange).

## Tool placement

Built-in tools (`agent_toolset_20260401`) run in the Qoder sandbox; business systems with HTTPS MCP endpoints connect via `mcp_servers` (type `http`) with Vault credentials (`static_bearer` / `mcp_oauth`); internal APIs and AgentDuet session actions are `type: custom` tools executed in the Backend Server; stdio MCP servers are republished as Streamable HTTP or kept as custom tools.

## Key invariants

- Serial queue per Qoder Session (new `user.message` during a turn returns 409).
- Inbound AgentDuet delivery is at-least-once: dedup on `IncomingMessage.id` / `call_id`; claim calls within 10 s.
- Two distinct session concepts: AgentDuet `Session` (telecom handle) vs Qoder Forward Session (`sess_…`); the Mapper owns the mapping.
- Usage reconciliation ladder: per-request `span.model_request_end` increments → cumulative `session.usage` → hourly `GET /usage/templates|identities` aggregates (Beijing-time hours, ≤744 h window) compared against a B3-side ledger.