---
kind: business_term
name: Business Glossary
slug: business_term
category: business_term
scope:
    - '**'
---

### Backend Server
- Definition：B3Networks' own integration service that sits between AgentDuet (channels) and Qoder Cloud Agents. It owns the AgentDuet SDK Adapter, Identity/Session mapper, Forward client, tool handlers, token manager, and admin module. Replaces the self-hosted Host Agent.

### Host Agent
- Definition：The legacy self-hosted AI agent runtime that B3Networks currently runs on its own servers. Being replaced by Qoder Cloud Agents in Forward Mode; shrinks down to just the Backend Server.

### Template
- Definition：A shared assistant baseline (`tmpl_…`) that defines the model, system prompt, up to 128 tools, up to 20 MCP servers, Skills, and files. One template can be reused across many Identities.

### Identity
- Definition：One end user/customer (`idn_…`); `external_id` maps to B3's phone number (unique, returns 409 on duplicate). Created when a new phone number messages for the first time; persists forever even after history is archived.

### Identity Config
- Definition：Per-user override of a Template (language, model, extra tools). Template + Config compile into the Session's effective config; `null` restores inheritance.

### Session
- Definition：One text conversation (`sess_…`), reused across turns; a new Session is created after a silence window. Has a Credits `budget`. Memory Store persists across sessions per Identity+Template pair (≤100 KiB per memory). Lifecycle states: running, idle/end_turn, idle/requires_action, terminated.

### SAT
- Definition：Short-lived access token. Two kinds here: Administrator SAT (≤12h, admin tasks) and Identity SAT (1s–12h, scoped to one Identity's sessions/config/vaults). Revocable via `auth_token_id`; cached per user and renewed before expiry.
- Aliases：Service Account Token

### SA Key
- Definition：Master key issued from the Qoder console, stored long-lived in B3's secrets store. Used only to mint SATs — never to call APIs directly. Rotated in the console.

### Credits
- Definition：Qoder's billing currency. Costs tracked per model request, per session, per Identity, per Template, per month. B3 keeps its own ledger and reconciles against Qoder's usage endpoints.

### Built-in tool
- Definition：Toolset that runs inside Qoder's Managed Sandbox (read file, run command). No B3 code involved.

### Custom tool
- Definition：Tool (`type: custom`, e.g. `lookup_order`) that pauses the session at `requires_action`; the Backend Server executes internal API or AgentDuet action and returns `user.custom_tool_result` keyed by the tool-call event ID. Permission policies: `always_allow`, `always_ask`, `always_deny`.

### Vault
- Definition：Write-only secret store in Qoder. Workspace Vault = shared credential; Identity Vault = per-user. Credential types: `static_bearer`, `mcp_oauth`, `environment_variable`.

### Qoder Hooks
- Definition：Device-side tripwires for Qoder CLI/IDE (not customer-facing): `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Stop`. A local collector (`/opt/b3/audit-collector`) ships details to the enterprise log platform (SLS/AgentLoop). Registered in `~/.qoder/settings.json` or `.qoder/settings.json`.

### Pilot
- Definition：The 9-item pre-go-live test plan executed in B3's own workspace: keys/badges lifecycle, two-customer isolation, MCP with dual vaults, hooks audit, stream recovery/idempotency, reply latency, voice in Indonesian and English, concurrency stability, multi-document Q&A with permission-aware citations.
