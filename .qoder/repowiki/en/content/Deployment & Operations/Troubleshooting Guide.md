# Troubleshooting Guide

<cite>
**Referenced Files in This Document**   
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Troubleshooting Guide](#troubleshooting-guide)
9. [Conclusion](#conclusion)

## Introduction
This troubleshooting guide focuses on the B3Networks integration with Qoder Cloud Agents in Forward Mode. It provides diagnostic procedures for authentication failures, message delivery issues, performance problems, voice conversation debugging, tool execution failures, and session management problems. The guidance is based on the documented architecture, token flow, event model, voice protocol, observability endpoints, and pilot scope.

## Project Structure
The repository contains a single architectural document describing the target system:
- Channels reach AgentDuet, which connects to the Backend Server.
- The Backend Server manages identity mapping, sessions, tools, tokens, and audio relay.
- Qoder Cloud Agents provide the managed agent runtime, SSE events, real-time voice, MCP tooling, usage aggregation, and audit hooks.

```mermaid
graph TB
Channel["Channels<br/>Telkomsel Network · WhatsApp"] --> AgentDuet["AgentDuet<br/>Telecom Layer"]
AgentDuet --> Backend["Backend Server<br/>Integration Service"]
Backend --> Qoder["Qoder Cloud Agents<br/>Forward Mode"]
Backend --> Secrets["Secrets Store<br/>SA Key"]
Backend --> Business["Business Systems<br/>Orders · CRM · Internal APIs"]
Qoder --> MCP["MCP Connector<br/>Vault Credentials"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Core Components
Key components involved in troubleshooting:
- **Token Manager**: Reads the SA Key from the secrets store and issues Administrator SAT and Identity SAT.
- **Identity and Session Mapper**: Maps end-user identifiers to `identity_id` and conversations to `session_id`.
- **Forward Client**: Creates sessions, submits events, consumes SSE streams, and handles retries.
- **Tool Handlers**: Execute custom tools against business systems or AgentDuet session actions.
- **AgentDuet SDK Adapter**: Handles inbound sessions, text replies, and call audio relay.
- **Realtime API (Beta)**: Voice WebSocket path carrying PCM16 audio, transcripts, and background work events.
- **Observability and Audit**: Event stream, event history, usage endpoints, console views, and hook-based audit collection.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Architecture Overview
The integration uses two short-lived tokens derived from a long-lived SA Key:
- **Administrator SAT**: Used for admin operations such as templates, identities, and usage.
- **Identity SAT**: Scoped to one end user’s sessions, configuration, and vaults.

```mermaid
sequenceDiagram
participant Secrets as "Secrets Store"
participant Backend as "Backend Server"
participant TokenExchange as "Token Exchange"
participant Gateway as "Forward API Gateway"
Backend->>Secrets : Read SA Key at startup
Secrets-->>Backend : SA Key returned
Backend->>TokenExchange : POST serviceToken/exchange
TokenExchange-->>Backend : Administrator SAT
Backend->>Gateway : Admin request with Administrator SAT
Gateway-->>Backend : 200 or error
Backend->>Gateway : POST /forward/identities/{id}/service_account_tokens
Gateway-->>Backend : Identity SAT + auth_token_id
Backend->>Gateway : Session request with Identity SAT
Gateway-->>Backend : 200 or SSE event stream
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Detailed Component Analysis

### Authentication Failures
Common causes:
- Invalid or rotated SA Key.
- Incorrect scopes or base URL in SDK client configuration.
- Expired Administrator SAT or Identity SAT.
- Permission policy blocking tool execution.

Diagnostic steps:
1. Verify the SA Key is present in the configured secrets store and readable at startup.
2. Confirm SDK client configuration includes the correct region, scopes, and base URL.
3. Validate Administrator SAT issuance via the token exchange endpoint.
4. Validate Identity SAT issuance per identity and check its lifetime.
5. Check permission policies for built-in and MCP tools (`always_allow`, `always_ask`, `always_deny`).
6. For development/testing, confirm PAT usage where applicable.

Resolution procedures:
- Rotate or restore the SA Key if invalid.
- Update SDK client configuration to match the documented environment variables and endpoints.
- Reissue Administrator SAT and Identity SAT after key rotation.
- Adjust tool permission policies when sensitive actions are blocked by `always_ask`.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Message Delivery Failures
Common causes:
- Channel connectivity issues between channels and AgentDuet.
- Missing or incorrect identity/session mapping.
- Rate limiting or quota exhaustion.
- Malformed messages or unsupported formats.

Diagnostic steps:
1. Inspect channel logs for connection errors and reconnection attempts.
2. Verify the mapping store has valid mappings:
   - `external_id` → `identity_id`
   - Conversation → `session_id`
3. Submit messages using the documented event format (`user.message`) and verify receipt through the event stream.
4. Monitor usage endpoints for budget limits; new requests return 400 once a Session budget is reached.
5. Validate message size constraints and encoding rules.

Resolution procedures:
- Restore channel connectivity and retry backoff behavior.
- Correct identity/session mappings before sending messages.
- Increase Session budgets or adjust quotas when rate-limited.
- Normalize message payloads to the expected schema.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Performance Troubleshooting
Symptoms:
- Slow first reply times.
- High memory usage due to large context or file uploads.
- Resource contention across parallel sessions.

Diagnostic steps:
1. Measure first reply time from `user.message` to the first `agent.message`.
2. Review usage aggregation for Credits consumption by model generation and context compaction.
3. Check file upload sizes and number of mounted documents.
4. Evaluate concurrency levels and session counts against pilot targets.
5. Use the Template Debugger and Evaluation Console to validate prompt/tool behavior.

Resolution procedures:
- Optimize prompts and reduce unnecessary context.
- Limit concurrent sessions and tune retry/backoff parameters.
- Manage file mounts carefully; each file can be up to 500 MiB.
- Select appropriate models from the catalog to balance latency and cost.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Voice Conversation Debugging
Common issues:
- WebSocket connection failures.
- Audio format mismatches.
- Transcript delays or missing background work events.
- Interruption handling not clearing playback queues.

Diagnostic steps:
1. Create a realtime conversation with required `identity_id`, `template_id`, and `Idempotency-Key`.
2. Connect via WebSocket and wait for `voice.ready`.
3. Send input audio frames as PCM16, 16 kHz, mono, Base64-encoded.
4. Observe transcript events (`transcript.delta`, `transcript.final`) and work events (`work.accepted`, `work.running`, `work.completed`, `work.failed`).
5. Handle interruptions by stopping playback and clearing queues.
6. Close the connection with `connection.close` and verify `connection.closed`.

Resolution procedures:
- Ensure proper audio frame formatting and sampling rates.
- Implement robust WebSocket reconnection and idempotent conversation creation.
- Process interruption signals promptly to avoid stale audio playback.
- Log all voice events for correlation with backend session state.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Tool Execution Failures
Common issues:
- Custom tool handler errors.
- MCP server connectivity or credential problems.
- Permission policy requiring approval but no confirmation received.
- Duplicate tool callbacks causing duplicate business actions.

Diagnostic steps:
1. Capture `agent.custom_tool_use` events and correlate with backend tool handler logs.
2. Validate MCP server URLs and Vault credentials.
3. Check permission policies; `always_ask` requires a `user.tool_confirmation` event.
4. Deduplicate tool calls by event ID to ensure exactly one business action per tool call.
5. Return `user.custom_tool_result` with properly formatted content.

Resolution procedures:
- Fix MCP server connectivity and refresh Vault credentials.
- Provide explicit approvals for sensitive tools.
- Implement idempotent handlers keyed by tool call event ID.
- Validate tool input schemas and response formats.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Session Management Problems
Common issues:
- Sessions stuck in `requires_action`.
- Unexpected termination or rescheduling.
- Budget limits preventing new requests.
- Inconsistent state after SSE disconnects.

Diagnostic steps:
1. Inspect `session.status_idle.stop_reason.type`:
   - `end_turn`: turn completed; forward reply and wait for next message.
   - `requires_action`: send `user.custom_tool_result` or `user.tool_confirmation`.
2. Monitor session lifecycle transitions: idle → running → idle/requires_action → terminated/rescheduling.
3. Check Session budget; new requests return 400 when limit is reached.
4. Reconnect SSE streams and replay missed events using event history.

Resolution procedures:
- Complete pending tool results or confirmations.
- Raise Session budgets when necessary.
- Implement robust SSE consumer with retry backoff and event deduplication.
- Use event history to reconcile state after reconnects.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Dependency Analysis
The integration depends on several external services and internal components:
- **Secrets Store**: Provides the SA Key.
- **Token Exchange**: Issues Administrator SAT.
- **Forward API Gateway**: Routes admin and session requests.
- **AgentDuet**: Manages telecom sessions and audio relay.
- **Business Systems**: Accessed via custom tools or MCP connectors.
- **Vault**: Supplies MCP credentials.

```mermaid
graph TB
Secrets["Secrets Store"] --> Backend["Backend Server"]
Backend --> TokenExchange["Token Exchange"]
Backend --> Gateway["Forward API Gateway"]
Backend --> AgentDuet["AgentDuet"]
Backend --> Business["Business Systems"]
Gateway --> MCP["MCP Connector"]
MCP --> Vault["Vault"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Performance Considerations
- First reply latency varies by model, context length, and tool use.
- Credits are consumed separately for model generation and context compaction.
- File Q&A and multi-document retrieval increase processing time and memory usage.
- Concurrency should be tuned to maintain stable operation under load.
- Usage reconciliation aggregates data hourly; monitor trends over 7-day windows.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Step-by-Step Resolution Procedures

#### Authentication Failures
1. Confirm SA Key availability and correctness in the secrets store.
2. Validate SDK client configuration: region, scopes, base URL.
3. Test Administrator SAT issuance via token exchange.
4. Test Identity SAT issuance per identity.
5. Review tool permission policies and adjust as needed.

#### Message Delivery Failures
1. Check channel connectivity and AgentDuet session status.
2. Verify identity/session mappings in the mapping store.
3. Send a test `user.message` and observe event stream.
4. Check Session budget and usage endpoints for rate limits.
5. Normalize message payload to expected schema.

#### Performance Degradation
1. Record first reply time and compare with reference runs.
2. Analyze Credits usage by model and context compaction.
3. Reduce context size and limit file mounts.
4. Tune concurrency and retry/backoff settings.
5. Use Template Debugger to validate prompt/tool behavior.

#### Voice Conversation Issues
1. Create conversation with required parameters and Idempotency-Key.
2. Establish WebSocket connection and wait for `voice.ready`.
3. Send PCM16 audio frames at 16 kHz, mono, Base64-encoded.
4. Monitor transcript and work events.
5. Handle interruptions and close connections cleanly.

#### Tool Execution Failures
1. Correlate `agent.custom_tool_use` events with backend logs.
2. Validate MCP server connectivity and Vault credentials.
3. Provide approvals for `always_ask` tools.
4. Deduplicate tool calls by event ID.
5. Return well-formed `user.custom_tool_result`.

#### Session Management Problems
1. Check `stop_reason.type` and complete pending actions.
2. Monitor session state transitions.
3. Adjust Session budgets when rate-limited.
4. Reconnect SSE streams and replay events.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Conclusion
Effective troubleshooting of the B3Networks Qoder Integration requires understanding the token lifecycle, event-driven session model, voice protocol, and observability surfaces. By validating authentication, ensuring correct message formats, monitoring performance metrics, and following step-by-step resolution procedures, operators can diagnose and resolve common issues across authentication, messaging, performance, voice, tools, and session management.

[No sources needed since this section summarizes without analyzing specific files]