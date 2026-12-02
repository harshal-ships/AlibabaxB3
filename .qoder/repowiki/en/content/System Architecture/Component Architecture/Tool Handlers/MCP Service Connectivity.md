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
This document explains how Model Context Protocol (MCP) service connectivity is integrated within the Tool Handlers framework as part of the B3Networks integration with Qoder Cloud Agents. It covers configuration and connection to external MCP services, protocol-specific communication patterns, service discovery via mcp_servers, authentication mechanisms using Vault credentials, request/response formatting, error handling strategies, retry logic, health monitoring, security considerations, and best practices for integrating various MCP service types.

## Project Structure
The repository contains a single architecture guide that describes the end-to-end integration between B3Networks’ Backend Server and Qoder Cloud Agents. The MCP connectivity is implemented through:
- Template configuration that declares mcp_servers and vaults
- Qoder’s MCP Connector that calls business MCP services directly using mcp_servers
- Vault-backed credentials for MCP OAuth flows
- Tool permissions that gate MCP tool usage

```mermaid
graph TB
subgraph "Backend Server"
TS["Tool Handlers"]
TM["Token Manager"]
AM["Admin Module"]
end
subgraph "Qoder Cloud Agents"
FL["Forward Layer"]
AL["Agent Loop"]
MC["MCP Connector"]
VS["Vaults"]
end
subgraph "External Systems"
MS1["Business MCP Service A"]
MS2["Business MCP Service B"]
end
TS --> AL
AL --> MC
MC --> MS1
MC --> MS2
MC -.-> VS
AM --> FL
TM --> FL
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Core Components
- Forward Client: Manages sessions, consumes SSE events, and implements retry backoff when communicating with Qoder Cloud Agents.
- Tool Handlers: Execute custom tools on the Backend Server for internal APIs and AgentDuet session actions.
- MCP Connector: Enables direct agent calls to MCP services declared in mcp_servers, with credentials supplied by Vaults.
- Token Manager: Issues short-lived Administrator SAT and Identity SAT tokens from a long-lived SA Key stored in a secrets store.
- Admin Module: Maintains Templates, Identities, and Usage; used to configure mcp_servers and vaults.

Key responsibilities relevant to MCP connectivity:
- Declaring mcp_servers in Template configuration
- Supplying Vault credentials for MCP OAuth
- Enforcing per-tool permission policies
- Handling retries and event streaming for robustness

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Architecture Overview
The MCP flow integrates Business MCP Services into the Agent Loop via the MCP Connector. The Backend Server configures the runtime through Templates and Identities, while Vault provides per-service credentials.

```mermaid
sequenceDiagram
participant User as "End User"
participant AD as "AgentDuet"
participant BS as "Backend Server"
participant FC as "Forward Client"
participant QA as "Qoder Cloud Agents"
participant AL as "Agent Loop"
participant MC as "MCP Connector"
participant MS as "Business MCP Service"
participant VS as "Vault"
User->>AD : Message or Voice
AD->>BS : Inbound session/event
BS->>FC : Create Session / Submit events
FC->>QA : HTTPS/SSE with Identity SAT
QA->>AL : Planning and tool routing
AL->>MC : Call MCP tool
MC->>VS : Resolve credentials
MC->>MS : Streamable HTTP call
MS-->>MC : Tool result
MC-->>AL : Result
AL-->>FC : agent.message or tool result
FC-->>BS : Event stream
BS-->>AD : Reply to user
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Detailed Component Analysis

### MCP Service Discovery and Configuration
- Service discovery is declarative via mcp_servers in the Template configuration. Each entry defines an MCP server name, transport type, and URL.
- Vault entries are enabled in the Template to supply credentials at runtime.

Configuration elements:
- mcp_servers: Map of server names to transport configurations (e.g., http).
- vaults: Enable one or more Vault providers for credential resolution.

Best practices:
- Use stable hostnames and TLS endpoints for MCP servers.
- Separate environments (dev/stage/prod) with distinct mcp_servers and vaults.
- Validate URLs and transport types during Template validation.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:137-145](file://B3Networks Qoder Integration Architecture.html#L137-L145)

### Authentication Mechanisms for MCP Services
- MCP services authenticate via Vault-backed credentials. The supported pattern shown is mcp_oauth, including access_token, expires_at, and refresh metadata.
- Credentials are resolved by the MCP Connector at call time, ensuring least-privilege and rotation without changing Templates.

Operational guidance:
- Store MCP OAuth client secrets and tokens in Vault.
- Configure refresh workflows so tokens remain valid beyond their expiry.
- Rotate credentials regularly and monitor expiration timestamps.

Security considerations:
- Never embed MCP tokens in Templates or logs.
- Restrict Vault access to only the identities required for MCP operations.
- Enforce TLS for all MCP endpoints.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:159-168](file://B3Networks Qoder Integration Architecture.html#L159-L168)

### Request/Response Formatting and Protocol Patterns
- MCP services are accessed over Streamable HTTP. The MCP Connector handles protocol framing and streaming semantics.
- Tool results are returned to the Agent Loop, which then formats responses for the user via agent.message or tool result events.

Implementation notes:
- Ensure MCP services implement the expected Streamable HTTP contract.
- Handle partial or streamed responses gracefully in the MCP Connector.
- Normalize errors from MCP services into consistent tool failure messages.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Tool Permissions and Governance
- MCP toolsets are declared with a type of mcp_toolset and bound to a specific mcp_server_name.
- Per-tool permission_policy controls whether the tool requires explicit user confirmation (e.g., always_ask).

Governance recommendations:
- Apply conservative permission policies for write or destructive tools.
- Audit tool usage via hooks and observability pipelines.
- Review and update tool permissions as MCP services evolve.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:146-158](file://B3Networks Qoder Integration Architecture.html#L146-L158)

### Retry Logic and Resilience
- The Forward Client implements retry backoff for SSE consumption and session interactions with Qoder Cloud Agents.
- For MCP calls, resilience should be enforced at the MCP Connector level with timeouts, retries, and circuit breakers where appropriate.

Resilience checklist:
- Implement exponential backoff with jitter for transient failures.
- Set strict timeouts for MCP requests to avoid resource leaks.
- Monitor error rates and latency percentiles for MCP services.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Health Monitoring and Observability
- Hooks can be attached to key lifecycle events such as UserPromptSubmit, PostToolUse, and Stop to collect audit data and trigger alerts.
- Track MCP service availability, token refresh success, and SSE stream stability.

Monitoring strategy:
- Emit metrics for MCP call success/failure, latency, and token refresh outcomes.
- Integrate with centralized logging and alerting systems.
- Use hooks to capture sensitive audit trails without exposing secrets.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:196-200](file://B3Networks Qoder Integration Architecture.html#L196-L200)

### Error Handling Strategies
- Distinguish between transient network errors, authentication failures, and MCP service errors.
- Surface actionable error messages to users while preserving detailed diagnostics for operators.
- Leverage Vault error codes to detect misconfiguration or expired credentials.

Error handling guidelines:
- Retry only idempotent operations with bounded attempts.
- Fail fast on invalid MCP server URLs or unsupported transports.
- Log correlation IDs across Backend Server, Qoder Cloud Agents, and MCP services.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Practical Examples of Integrating Various MCP Service Types
- CRM MCP Service: Declare an http-based mcp_server pointing to the CRM endpoint; enable Vault for OAuth credentials; restrict high-risk tools with always_ask policy.
- Order Management MCP Service: Use Vault-managed API keys or OAuth; implement retry and timeout policies; expose read-only tools by default.
- Internal Data MCP Service: Place behind corporate firewall; use mutual TLS if supported; restrict tool permissions to approved operations.

Integration steps:
1. Add mcp_server entry in Template configuration.
2. Configure Vault credentials for the MCP service.
3. Define toolsets and set permission policies.
4. Test with sandboxed identities and limited scopes.
5. Roll out gradually with monitoring and rollback plans.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:137-168](file://B3Networks Qoder Integration Architecture.html#L137-L168)

### Security Considerations and Best Practices
- Secrets management: Keep SA Keys and MCP tokens in Vault; never hardcode them.
- Least privilege: Scope Administrator SAT and Identity SAT appropriately; limit MCP tool permissions.
- Transport security: Enforce TLS for all MCP endpoints and Qoder API communications.
- Auditability: Use hooks to record tool usage and MCP interactions for compliance.
- Rotation: Automate token refresh and credential rotation; monitor expirations.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Dependency Analysis
The following diagram shows the dependency relationships among components involved in MCP connectivity.

```mermaid
graph LR
TS["Tool Handlers"] --> AL["Agent Loop"]
AL --> MC["MCP Connector"]
MC --> MS["Business MCP Service"]
MC --> VS["Vault"]
AM["Admin Module"] --> FL["Forward Layer"]
TM["Token Manager"] --> FL
FC["Forward Client"] --> FL
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Performance Considerations
- Prefer streaming MCP responses to reduce latency and memory usage.
- Cache short-lived tokens (Administrator SAT, Identity SAT) in process memory with safe refresh windows.
- Tune retry backoff parameters based on observed MCP service error profiles.
- Monitor SSE stream throughput and reconnect frequency.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- MCP server unreachable: Validate mcp_server URL and TLS configuration; check network policies and DNS resolution.
- Authentication failures: Verify Vault credentials, token expiration, and refresh configuration; ensure correct mcp_server_url mapping.
- Permission denials: Review tool permission_policy settings and scope of MCP toolsets.
- SSE disconnections: Inspect Forward Client retry backoff and network stability; verify Qoder Cloud Agents availability.

Diagnostic steps:
- Check hooks output for PostToolUse and Stop events to trace MCP calls.
- Correlate logs across Backend Server, Qoder Cloud Agents, and MCP services using session and identity identifiers.
- Validate Template configuration for mcp_servers and vaults entries.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:196-200](file://B3Networks Qoder Integration Architecture.html#L196-L200)

## Conclusion
MCP service connectivity in the Tool Handlers framework is achieved through declarative mcp_servers configuration, Vault-backed authentication, and the MCP Connector’s direct calls to business systems. Robustness is ensured via retry backoff in the Forward Client, while governance and security are enforced through tool permissions and Vault-managed credentials. Following the best practices outlined here will help integrate diverse MCP services safely and reliably.

[No sources needed since this section summarizes without analyzing specific files]