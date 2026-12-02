# Monitoring & Observability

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
10. [Appendices](#appendices)

## Introduction
This document defines the monitoring and observability strategy for the B3Networks Qoder Integration. It covers structured logging, metrics collection, alerting, dashboards, health checks, performance profiling, audit logging, and usage tracking for billing and compliance. The guidance is grounded in the integration architecture and the observability, audit, and reconciliation capabilities described in the project documentation.

## Project Structure
The repository contains a single architecture guide that describes the end-to-end system, including the Backend Server, AgentDuet, Qoder Cloud Agents, token issuance, session events, usage aggregation, and hooks-based auditing. All observability recommendations below are aligned with these components and their documented interfaces.

```mermaid
graph TB
subgraph "Channels"
CH1["Telkomsel Network"]
CH2["WhatsApp"]
end
subgraph "AgentDuet and B3 Resources"
AD["AgentDuet"]
MAP["Mapping Store<br/>external_id -> identity_id<br/>conversation -> session_id"]
BUS["B3 Business Systems"]
SEC["Secrets Store<br/>SA Key"]
MCP["Business MCP Services"]
end
subgraph "Backend Server"
SDK["AgentDuet SDK Adapter"]
IMS["Identity and Session Mapper"]
FC["Forward Client"]
TH["Tool Handlers"]
TM["Token Manager"]
ADM["Admin Module"]
end
subgraph "Qoder Cloud Agents"
GW["Forward API Gateway"]
RT["Realtime API (Beta)"]
LOOP["Agent Loop"]
MC["Model Catalog"]
SESS["Sessions and Events"]
SANDBOX["Managed Sandbox"]
FILES["Files · Memory · Drive"]
USAGE["Usage Aggregation"]
POL["Policies · Vault"]
end
CH1 --> AD
CH2 --> AD
AD --> SDK
SDK --> IMS
IMS --> FC
FC --> GW
FC --> TH
TH --> BUS
TH --> MCP
TM --> SEC
ADM --> GW
GW --> LOOP
LOOP --> MC
LOOP --> SESS
LOOP --> SANDBOX
LOOP --> FILES
SESS --> USAGE
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Core Components
- Backend Server
  - AgentDuet SDK Adapter: Inbound sessions, text replies, audio relay.
  - Identity and Session Mapper: Maps external identifiers to identity_id and conversation to session_id.
  - Forward Client: Creates sessions, submits events, consumes SSE streams, implements retry backoff.
  - Tool Handlers: Executes custom tools against business APIs and AgentDuet session actions.
  - Token Manager: Retrieves SA Key from secrets store; issues and caches Administrator SAT and Identity SAT.
  - Admin Module: Manages Templates and Identities; reads usage data.

- Qoder Cloud Agents
  - Forward API Gateway: HTTPS endpoints for sessions and admin operations.
  - Realtime API (Beta): Voice conversations over WSS with PCM16 audio.
  - Agent Loop: Planning, tool routing, validation.
  - Sessions and Events: State, trace, and usage per session.
  - Usage Aggregation: Counts, active time, and Credits by Template and Identity.

- External Integrations
  - Secrets Store: Holds SA Key.
  - Business MCP Services: Streamable HTTP endpoints used via mcp_servers.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Architecture Overview
The observability surface spans three layers:
- Backend Server layer: operational logs, request tracing, retries, tool execution outcomes, token lifecycle, and mapping consistency.
- Qoder Cloud Agents layer: live event stream, event history, session state transitions, model requests, and usage aggregation.
- Channel and telecom layer: inbound message ingestion and outbound reply delivery through AgentDuet.

```mermaid
sequenceDiagram
participant User as "End User"
participant Channels as "Channels"
participant AD as "AgentDuet"
participant BS as "Backend Server"
participant FC as "Forward Client"
participant GW as "Forward API Gateway"
participant AG as "Agent Loop"
participant EV as "Sessions and Events"
User->>Channels : Message or call
Channels->>AD : Inbound session
AD->>BS : Deliver inbound
BS->>FC : Create session / submit user.message
FC->>GW : HTTPS request
GW->>AG : Start agent loop
AG-->>EV : Emit events (user/agent/tool/model)
EV-->>FC : SSE event stream
FC-->>BS : Process events
BS-->>AD : agent.message or tool result
AD-->>Channels : Reply or action
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Detailed Component Analysis

### Logging Strategy
- Structured logging fields
  - Correlation keys: external_id, identity_id, session_id, template_id, channel, endpoint, request_id.
  - Lifecycle markers: session_created, user_message_received, agent_message_sent, tool_called, tool_result_received, token_issued, token_expired, error_occurred.
  - Outcome indicators: status_code, stop_reason.type, success/failure flags, retry_count, latency_ms.
- Log aggregation
  - Backend Server logs: SDK adapter I/O, mapper lookups, forward client retries, tool handler results, token manager operations, admin module calls.
  - Qoder Cloud Agents logs: Live event stream and event history provide machine-readable traces for downstream collectors.
- Retention policies
  - Operational logs: retain for a defined period based on compliance needs; archive older logs to cold storage.
  - Event traces: use the event history endpoint for bounded retention and export to long-term storage if required.
  - Audit records: retain according to enterprise policy; ensure immutability where applicable.

[No sources needed since this section provides general guidance]

### Metrics Collection
- System performance
  - Request latency p50/p95/p99 for session creation, event submission, and SSE consumption.
  - Retry counts and backoff durations for Forward Client.
  - Audio relay latency and drop rate for voice channels.
- Message processing rates
  - Inbound messages per minute by channel.
  - Outbound replies per minute.
  - Tool call throughput and failure rate.
- Authentication success/failure rates
  - Token issuance success vs failure.
  - SAT refresh and expiration handling.
- Resource utilization
  - CPU, memory, disk I/O, network bandwidth for Backend Server instances.
  - Concurrency limits for SSE consumers and tool handlers.
- Model and usage metrics
  - Credits consumed per session, identity, and template.
  - Active sessions and active identities.
  - Model request counts and token usage where available.

[No sources needed since this section provides general guidance]

### Alerting Configuration
- Critical system events
  - Forward Client connection failures to Forward API Gateway.
  - SSE stream interruptions beyond threshold.
  - Tool handler errors exceeding error budget.
  - Token issuance failures or unexpected expirations.
- Error thresholds
  - HTTP 4xx/5xx rate spikes on admin or session endpoints.
  - High retry counts indicating upstream instability.
- Capacity warnings
  - Queue backlog growth for inbound messages or tool results.
  - Memory pressure or CPU saturation on Backend Server nodes.
  - Near-limit credit consumption per session or identity.

[No sources needed since this section provides general guidance]

### Dashboards and Health Checks
- Dashboards
  - Operations: request latency, error rates, retry counts, tool success rate.
  - Messaging: inbound/outbound rates, channel breakdown.
  - Authentication: token issuance success/failure, SAT lifetime distribution.
  - Usage: active sessions, active identities, credits consumed by template and identity.
  - Qoder Cloud Agents: live event stream activity, session states, model usage trends.
- Health check endpoints
  - Liveness/readiness probes for Backend Server services.
  - Upstream connectivity checks to Forward API Gateway and business systems.
  - Secret availability probe for SA Key access.

[No sources needed since this section provides general guidance]

### Performance Profiling Tools
- Backend Server
  - Profile SDK adapter I/O, mapper lookups, tool handler execution paths.
  - Analyze SSE consumer concurrency and backpressure behavior.
- Qoder Cloud Agents
  - Use the live event stream and event history to reconstruct timelines.
  - Correlate model request timing with first-reply latency.

[No sources needed since this section provides general guidance]

### Audit Logging and Compliance
- Agent Runtime Audit
  - Each event carries id, type, session_id, processed_at; tool call events include input and result.
  - Sensitive actions require confirmation; allow/deny decisions recorded as user.tool_confirmation events.
  - Token issuance returns auth_token_id, service_account_id, credential_id; revocation includes reason.
  - Memory changes produce immutable versions listed and readable.
  - Administrative operations recorded in organization Audit Log.
- Hooks-based Auditing
  - Hook events capture SessionStart, UserPromptSubmit, PostToolUse, Stop.
  - Collector adds device user context, reads transcript path, and uploads records to enterprise log platform.
  - Supports review of prompts, assistant replies, and tool activity; links records via session_id.

```mermaid
flowchart TD
A["Hook Triggered<br/>SessionStart/UserPromptSubmit/PostToolUse/Stop"] --> B["Collector Process<br/>JSON on stdin"]
B --> C["Enrich Record<br/>device user, session_id, timestamp"]
C --> D["Upload to Enterprise Log Platform"]
D --> E["Administrator Search and Analysis"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:195-203](file://B3Networks Qoder Integration Architecture.html#L195-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:195-203](file://B3Networks Qoder Integration Architecture.html#L195-L203)

### Usage Tracking for Billing
- Reconciliation levels
  - Model request: span.model_request_end with model_usage.credits; deduplicated by event ID.
  - Session: session.usage and latest total_credits.
  - Identity: aggregated hourly with session count, active seconds, and Credits.
  - Template: aggregated hourly with active Identities, session count, active seconds, and Credits.
  - Account: current stats for Identities, Templates, and Sessions.
  - Service Account: deduction from Dedicated Credits and quota.
- Ledger and comparison
  - Backend Server stores external_id, identity_id, session_id, and latest total_credits per session.
  - Usage endpoints called periodically, filtered by identity_ids or template_ids, compared with ledger totals.
- Budget enforcement
  - Per-session budget limit enforced; new requests return 400 when limit reached; running executions complete; sessions resume after limit raised.

```mermaid
flowchart TD
Start(["Reconciliation Cycle"]) --> ReadUsage["Read Usage Endpoints<br/>by identity/template"]
ReadUsage --> Aggregate["Aggregate Hourly Totals"]
Aggregate --> Compare["Compare with Backend Ledger"]
Compare --> Discrepancy{"Discrepancy?"}
Discrepancy --> |Yes| Investigate["Investigate Missing/Duplicate Events"]
Discrepancy --> |No| Close["Close Cycle"]
Investigate --> Adjust["Adjust Ledger or Correct Events"]
Adjust --> Compare
Close --> End(["Next Cycle"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:195-203](file://B3Networks Qoder Integration Architecture.html#L195-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:195-203](file://B3Networks Qoder Integration Architecture.html#L195-L203)

## Dependency Analysis
Observability depends on stable integrations across multiple boundaries:
- Backend Server depends on AgentDuet for telecom access and on Qoder Cloud Agents for session management and event streaming.
- Token Manager depends on Secrets Store for SA Key and on Token Issuance endpoints for SAT lifetimes.
- Tool Handlers depend on Business Systems and MCP Services for custom tool execution.
- Usage reconciliation depends on consistent event IDs and reliable usage aggregation endpoints.

```mermaid
graph LR
AD["AgentDuet"] --> BS["Backend Server"]
SEC["Secrets Store"] --> TM["Token Manager"]
TM --> GW["Forward API Gateway"]
BS --> GW
TH["Tool Handlers"] --> BUS["Business Systems"]
TH --> MCP["MCP Services"]
GW --> SESS["Sessions and Events"]
SESS --> USAGE["Usage Aggregation"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Performance Considerations
- Minimize SSE reconnection overhead by implementing exponential backoff and jitter.
- Batch tool results where appropriate to reduce event volume while preserving traceability.
- Cache short-lived tokens with safe refresh strategies to avoid unnecessary token issuance churn.
- Monitor audio relay latency and packet loss for voice channels; adjust buffer sizes as needed.
- Track model request duration and token usage to detect regressions in response times.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- No events received
  - Verify Forward Client connectivity to Forward API Gateway.
  - Check SSE stream continuity and retry behavior.
  - Inspect session state transitions for unexpected termination.
- High error rates
  - Review tool handler logs for upstream business system failures.
  - Validate token validity and expiration handling.
  - Confirm mapping store entries for external_id to identity_id and conversation to session_id.
- Usage discrepancies
  - Deduplicate events by event ID.
  - Ensure usage endpoints are queried within supported windows and time alignment.
  - Cross-check session budgets and credit deductions.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:195-203](file://B3Networks Qoder Integration Architecture.html#L195-L203)

## Conclusion
A robust observability program for the B3Networks Qoder Integration combines structured logging, comprehensive metrics, proactive alerting, clear dashboards, and strong audit trails. Leveraging the Backend Server’s control plane and Qoder Cloud Agents’ event-driven runtime enables end-to-end visibility into messaging, authentication, tool execution, and usage. With disciplined reconciliation and hooks-based auditing, operators can maintain reliability, compliance, and accurate billing.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### API Surfaces Relevant to Observability
- Live Event Stream: GET /sessions/{id}/events/stream
- Event History: GET /sessions/{id}/events
- Usage Endpoints: GET /usage/identities, GET /usage/templates, GET /identities/stats
- Token Issuance: POST /api/v1/serviceToken/exchange; POST /forward/identities/{id}/service_account_tokens

**Section sources**
- [B3Networks Qoder Integration Architecture.html:195-203](file://B3Networks Qoder Integration Architecture.html#L195-L203)