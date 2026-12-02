# MCP Service Connectivity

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
This document explains how Model Context Protocol (MCP) services are integrated into the B3Networks Qoder Integration. It focuses on:
- The role of MCP in the target architecture and how it differs from custom tools.
- How MCP servers are discovered, configured, and connected through Qoder Cloud Agents.
- How credentials flow from a Vault to MCP connectors.
- Practical guidance for implementing MCP connectors for databases, APIs, and legacy systems.
- Operational concerns such as configuration, connection behavior, retry patterns, monitoring, and troubleshooting.

The content is derived from the provided integration architecture documentation and is intended for engineers building or operating MCP-based business services that participate in Qoder Cloud Agent sessions.

## Project Structure
The repository contains a single architectural guide describing the end-to-end integration between B3Networks channels, the Backend Server, and Qoder Cloud Agents. MCP connectivity is part of the agent runtime layer where Cloud Agents call external MCP services directly using an `mcp_servers` configuration.

```mermaid
graph TB
Channels["Channels<br/>Telkomsel Network · WhatsApp"] --> AgentDuet["AgentDuet<br/>Telecom Layer"]
AgentDuet --> Backend["Backend Server<br/>Integration Service"]
Backend --> ForwardClient["Forward Client<br/>Sessions · SSE consumer · Retry backoff"]
ForwardClient --> QCA["Qoder Cloud Agents<br/>Forward API Gateway"]
QCA --> AgentLoop["Agent Loop<br/>Planning · Tools · Validation"]
AgentLoop --> MCPC["MCP Connector<br/>Credentials from Vault"]
MCPC --> BusinessMCP["Business MCP Services<br/>HTTPS Endpoint<br/>Streamable HTTP"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

## Core Components
The following components are central to MCP service connectivity within this integration:

- Backend Server
  - Owns session lifecycle with Qoder Cloud Agents.
  - Manages tokens and forwards user messages and tool results.
  - Hosts custom tool handlers for internal APIs and AgentDuet actions.

- Qoder Cloud Agents
  - Managed agent runtime that executes templates, runs the agent loop, and calls tools and MCP services.
  - Uses `mcp_servers` to connect to external MCP services.

- MCP Connector
  - Connects agents to business MCP services.
  - Receives credentials from a Vault.
  - Communicates over HTTPS using Streamable HTTP.

- Business MCP Services
  - External services exposing MCP endpoints.
  - Provide tools and resources consumed by the agent loop.

- Secrets Store and Vault
  - Secrets Store holds long-lived keys used by the Backend Server.
  - Vault provides per-MCP-server credentials such as OAuth access tokens.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

## Architecture Overview
The target architecture moves the agent runtime to Qoder Cloud Agents. Custom tools continue to run in the Backend Server, while MCP services are called directly by Cloud Agents. Credentials for MCP services come from a Vault, and MCP servers are declared under `mcp_servers`.

```mermaid
sequenceDiagram
participant Channel as "Channel"
participant AD as "AgentDuet"
participant BS as "Backend Server"
participant FC as "Forward Client"
participant Q as "Qoder Cloud Agents"
participant AL as "Agent Loop"
participant MC as "MCP Connector"
participant MS as "Business MCP Service"
Channel->>AD : Inbound message
AD->>BS : SDK adapter event
BS->>FC : Create session / send message
FC->>Q : Forward API request
Q->>AL : Start agent loop
AL->>MC : Resolve MCP server and tool
MC->>MS : Call MCP endpoint
MS-->>MC : Tool result
MC-->>AL : Result
AL-->>Q : Agent response
Q-->>BS : SSE event stream
BS-->>AD : Reply delivery
AD-->>Channel : User-facing reply
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

## Detailed Component Analysis

### MCP Protocol Fundamentals in This Integration
- MCP services are external business systems exposed as MCP endpoints.
- They are accessed via `mcp_servers` configuration in the template.
- Communication uses HTTPS and Streamable HTTP.
- Credentials are supplied by a Vault rather than being embedded in the template.

Key implications:
- MCP tools are not executed inside the Backend Server; they are invoked by Cloud Agents.
- Authentication for MCP services is decoupled from Qoder authentication and managed through Vault entries.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

### Service Discovery and Connection Management
- Service discovery is configuration-driven: each MCP server is declared under `mcp_servers` with a name, type, and URL.
- The example shows an HTTP MCP server with a base URL pointing to the MCP endpoint.
- Connection management is handled by the MCP connector inside Qoder Cloud Agents, which resolves the server and invokes tools based on the template’s toolset configuration.

Operational notes:
- Ensure the MCP server URL is reachable from the Qoder runtime environment.
- Use stable hostnames and TLS-enabled endpoints.
- Keep the MCP server name consistent across template declarations and toolset permissions.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

### Standardized Interface for Connecting External Services
The integration defines a clear separation between:
- Template-level MCP server declaration (`mcp_servers`).
- Toolset-level permission policy for MCP tools.
- Vault-level credential storage for MCP authentication.

Configuration layers:
- Template declares MCP servers and vault references.
- Toolset maps MCP server names to specific tools and sets permission policies.
- Vault stores per-server credentials such as OAuth tokens and refresh metadata.

Authentication methods:
- MCP OAuth is supported through Vault credentials, including access tokens, expiration, and refresh information.

Error handling patterns:
- Errors from MCP services propagate through the agent loop and can be surfaced to users or handled by retry logic at higher layers.
- The Backend Server includes retry backoff for SSE consumption, which applies to overall session communication but does not replace MCP-level error handling.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

### Request and Response Transformation
- MCP tools are invoked by the agent loop against the MCP server URL.
- Requests and responses follow the MCP protocol semantics defined by the MCP service implementation.
- The Backend Server does not transform MCP payloads; transformation should occur in the MCP service itself or in custom tools when needed.

Best practices:
- Normalize input parameters in MCP tools before calling downstream systems.
- Return structured results so the agent loop can validate and present them clearly.
- Avoid leaking sensitive data in MCP responses; use Vault-managed secrets instead.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

### Practical Examples of Implementing MCP Connectors

#### Database Connector
- Expose MCP tools for read-only queries and safe write operations.
- Use connection pooling at the MCP service level to manage database connections efficiently.
- Map database schemas to MCP resource definitions where appropriate.
- Enforce least privilege by limiting tool permissions and scoping database access.

Implementation checklist:
- Define MCP endpoints for common database operations.
- Validate and sanitize inputs to prevent injection or unsafe queries.
- Return concise, structured results suitable for agent reasoning.
- Rotate database credentials through Vault and refresh MCP tokens as needed.

#### API Connector
- Wrap existing REST or GraphQL APIs behind MCP tools.
- Handle pagination, rate limits, and idempotency at the MCP service layer.
- Cache non-sensitive responses when appropriate to reduce load.
- Surface meaningful errors with actionable details for the agent loop.

Implementation checklist:
- Map API endpoints to MCP tools with clear parameter descriptions.
- Transform API responses into MCP-friendly structures.
- Implement retries with exponential backoff for transient failures.
- Log correlation IDs for end-to-end tracing.

#### Legacy System Connector
- Build an MCP adapter that translates MCP calls into legacy protocols (e.g., SOAP, file-based workflows, mainframe interfaces).
- Introduce a queue or job system for long-running legacy operations.
- Provide status polling tools if synchronous responses are not feasible.
- Secure legacy credentials through Vault and avoid embedding them in MCP requests.

Implementation checklist:
- Design MCP tools around business outcomes rather than low-level protocol details.
- Add timeouts and circuit breakers to protect against slow legacy systems.
- Monitor job queues and surface progress updates to the agent loop.
- Audit all interactions with legacy systems for compliance.

[No sources needed since this section provides conceptual implementation guidance]

### Service Configuration
Template configuration includes:
- `mcp_servers`: Declares MCP server entries with type and URL.
- `vaults`: References enabled vaults for credential resolution.
- `toolsets`: Maps MCP server names to specific tools and permission policies.

Example structure overview:
- MCP server entry: name, type, URL.
- Vault reference: vault identifier and enabled flag.
- Toolset entry: MCP server name, tool list, and permission policy.

Permission policy examples:
- Always ask before executing a tool.
- Allow execution based on identity or context.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

### Connection Pooling and Retry Mechanisms
- Connection pooling should be implemented at the MCP service level for efficient reuse of backend connections (database, HTTP clients, etc.).
- The Backend Server includes retry backoff for SSE consumption, ensuring resilience for session events.
- MCP-level retries should be designed carefully to avoid duplicate writes and to respect idempotency.

Recommendations:
- Use bounded connection pools with health checks.
- Apply exponential backoff with jitter for transient network errors.
- Distinguish between client errors, server errors, and timeout conditions.
- Record retry counts and failure reasons for observability.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

### Monitoring and Observability
Observability should cover both the Backend Server and the MCP services:

- Metrics to collect:
  - MCP tool invocation count and latency.
  - Success and failure rates by tool and MCP server.
  - Vault credential refresh events and token expiration warnings.
  - SSE event throughput and retry counts in the Backend Server.

- Logging:
  - Correlation IDs across Backend Server, Qoder Cloud Agents, and MCP services.
  - Structured logs for MCP requests and responses without sensitive data.
  - Audit logs for administrative actions and credential changes.

- Troubleshooting signals:
  - High retry rates indicate upstream instability or misconfiguration.
  - Frequent token refresh failures suggest Vault or OAuth issues.
  - Slow MCP responses may point to downstream bottlenecks or missing indexes.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

## Dependency Analysis
The MCP connectivity path depends on several components:

```mermaid
graph LR
Template["Template Config<br/>mcp_servers · vaults · toolsets"] --> QCA["Qoder Cloud Agents"]
QCA --> AgentLoop["Agent Loop"]
AgentLoop --> MCPC["MCP Connector"]
MCPC --> Vault["Vault<br/>MCP OAuth credentials"]
MCPC --> BusinessMCP["Business MCP Service"]
Backend["Backend Server"] --> QCA
Backend --> TokenMgr["Token Manager"]
TokenMgr --> Secrets["Secrets Store"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

Coupling and cohesion:
- MCP servers are loosely coupled to the agent runtime through standardized MCP endpoints.
- Credentials are decoupled from templates via Vault references.
- The Backend Server remains responsible for session orchestration and custom tools, while MCP calls are delegated to Cloud Agents.

External dependencies:
- HTTPS connectivity to MCP services.
- Vault service for credential retrieval.
- Qoder Forward API for session management and SSE streams.

Potential risks:
- Misconfigured MCP URLs cause immediate tool failures.
- Expired or invalid Vault credentials block MCP tool execution.
- Overly broad tool permissions increase risk exposure.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

## Performance Considerations
- Prefer stateless MCP tools where possible to scale horizontally.
- Use connection pooling and caching for expensive downstream calls.
- Limit payload sizes and avoid streaming large datasets unless necessary.
- Tune timeouts and retries to balance responsiveness and reliability.
- Monitor SSE event processing in the Backend Server to prevent backlog buildup.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common connectivity issues and resolutions:

- MCP server unreachable
  - Verify DNS resolution and TLS configuration.
  - Confirm firewall rules allow traffic from Qoder runtime to the MCP endpoint.
  - Check MCP server health and availability.

- Invalid or expired MCP credentials
  - Inspect Vault entries for the MCP server.
  - Refresh OAuth tokens and verify expiration timestamps.
  - Ensure the Vault reference is correctly enabled in the template.

- Tool permission denied
  - Review toolset configuration and permission policies.
  - Confirm the MCP server name matches the toolset mapping.
  - Adjust policies to align with security requirements.

- High latency or timeouts
  - Profile MCP service performance and downstream dependencies.
  - Increase timeouts cautiously and add circuit breakers.
  - Investigate database query performance or API rate limits.

- SSE retry storms
  - Check Backend Server retry backoff settings.
  - Identify upstream instability causing repeated failures.
  - Add metrics for retry counts and error categories.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-168](file://B3Networks Qoder Integration Architecture.html#L120-L168)

## Conclusion
MCP service connectivity in the B3Networks Qoder Integration enables Qoder Cloud Agents to call external business systems securely and consistently. By declaring MCP servers in templates, managing credentials through Vault, and enforcing tool permissions, organizations can integrate databases, APIs, and legacy systems into agent workflows. Operational success depends on robust configuration, resilient connection management, comprehensive observability, and proactive troubleshooting.

[No sources needed since this section summarizes without analyzing specific files]