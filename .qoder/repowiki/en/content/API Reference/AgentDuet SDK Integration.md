# AgentDuet SDK Integration

<cite>
**Referenced Files in This Document**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)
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
This document explains how to integrate the AgentDuet SDK for telecom channels (WhatsApp, SMS, Voice), covering integration points, callback mechanisms, phone number management, message routing, and call handling. It provides guidance on implementing custom handlers per channel, processing inbound messages, sending outbound communications, configuring channel-specific options, handling errors, testing strategies, platform considerations, and best practices for reliable telecom integrations.

## Project Structure
The repository contains a single architecture overview artifact that describes the integration design and components relevant to AgentDuet SDK usage. The documentation below synthesizes those architectural elements into actionable integration guidance.

```mermaid
graph TB
subgraph "AgentDuet SDK"
A["SDK Core"]
B["Channel Adapters<br/>WhatsApp | SMS | Voice"]
C["Router & Dispatcher"]
D["Telecom Abstraction Layer"]
end
subgraph "Your Application"
E["Custom Handlers"]
F["Business Logic"]
G["Storage / State"]
end
subgraph "External Telecom Providers"
H["WhatsApp Provider"]
I["SMS Provider"]
J["Voice Provider"]
end
A --> B
B --> C
C --> D
D --> H
D --> I
D --> J
E --> C
F --> E
G --> E
```

[No sources needed since this diagram shows conceptual workflow, not actual code structure]

## Core Components
- Channel Adapters: Encapsulate provider-specific protocols and credentials for WhatsApp, SMS, and Voice. They translate between SDK events and provider APIs.
- Router & Dispatcher: Routes inbound events to appropriate handlers based on channel, phone number, and message type. Dispatches outbound requests through the correct adapter.
- Telecom Abstraction Layer: Normalizes phone numbers, formats payloads, manages retries, rate limits, and error mapping across providers.
- Custom Handlers: Your application logic that processes inbound messages and composes outbound responses per business rules.

Key responsibilities:
- Phone number management: registration, validation, provisioning, and lifecycle.
- Message routing: inbound event classification and handler selection; outbound request orchestration.
- Call handling: session lifecycle, media control, and state transitions for voice calls.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Architecture Overview
The integration follows a layered approach:
- Inbound path: Provider -> Adapter -> SDK Core -> Router -> Handler -> Business Logic -> Storage/State.
- Outbound path: Business Logic -> Handler -> Router -> Adapter -> Provider.

```mermaid
sequenceDiagram
participant Provider as "Provider (WhatsApp/SMS/Voice)"
participant Adapter as "Channel Adapter"
participant SDK as "SDK Core"
participant Router as "Router & Dispatcher"
participant Handler as "Custom Handler"
participant App as "Business Logic"
Provider->>Adapter : "Inbound Event"
Adapter->>SDK : "Normalized Event"
SDK->>Router : "Dispatch Event"
Router->>Handler : "Invoke Handler"
Handler->>App : "Process Message"
App-->>Handler : "Response Payload"
Handler->>Router : "Outbound Request"
Router->>Adapter : "Send via Adapter"
Adapter->>Provider : "Deliver Message/Call"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Detailed Component Analysis

### Phone Number Management
- Registration and Provisioning: Register numbers with providers via the SDK’s telecom abstraction layer. Validate E.164 format and map to internal identifiers.
- Lifecycle: Track status (active, pending, suspended) and reconcile with provider states.
- Routing Keys: Use normalized phone numbers as primary keys for routing decisions and conversation context.

Best practices:
- Always normalize incoming numbers to E.164 before routing.
- Cache provider capabilities per number to optimize routing and fallbacks.
- Implement idempotent registration to handle retries safely.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Message Routing and Processing
- Classification: Determine channel type, direction (inbound/outbound), and message subtype (text, media, interactive).
- Handler Selection: Choose a handler by channel + phone number + message type. Support default handlers for unregistered routes.
- Enrichment: Attach metadata such as conversation ID, timestamp, and source provider.

```mermaid
flowchart TD
Start(["Inbound Event"]) --> Classify["Classify Channel & Type"]
Classify --> SelectHandler["Select Handler"]
SelectHandler --> Validate["Validate Payload"]
Validate --> Valid{"Valid?"}
Valid --> |No| ErrorPath["Map Error & Retry/Reject"]
Valid --> |Yes| Process["Invoke Handler"]
Process --> Compose["Compose Response"]
Compose --> Send["Route Outbound"]
Send --> End(["Done"])
ErrorPath --> End
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Call Handling (Voice)
- Session Lifecycle: Connect -> Media Negotiation -> Active -> Hold/Resume -> Disconnect.
- Control Plane: Manage call state, transfer, conference, and recording flags.
- Error Recovery: Handle network drops, provider timeouts, and invalid media streams with backoff and reconnection.

```mermaid
stateDiagram-v2
[*] --> Idle
Idle --> Connecting : "initiate_call()"
Connecting --> Active : "media_ok"
Connecting --> Failed : "error"
Active --> Holding : "hold()"
Holding --> Active : "resume()"
Active --> Disconnected : "hangup()"
Holding --> Disconnected : "hangup()"
Failed --> Idle : "retry or abort"
Disconnected --> [*]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Channel-Specific Configuration

#### WhatsApp
- Credentials: App ID, token, webhook secret.
- Webhooks: Subscribe to message, delivery, and status events.
- Templates: Pre-approve templates for outbound notifications; include variables and locale.
- Media: Supported types and size limits; prefer CDN links for large assets.

Configuration checklist:
- Enable required webhooks and verify signatures.
- Set up template library and versioning.
- Configure retry policies and dead-letter queues for failed deliveries.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

#### SMS
- Sender IDs: Alphanumeric vs numeric sender IDs per region.
- Encoding: Unicode support and concatenation for long messages.
- Delivery Reports: Map provider delivery statuses to SDK events.

Configuration checklist:
- Register sender IDs and test deliverability per country.
- Handle encoding and segmentation correctly.
- Monitor delivery reports and reconcile failures.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

#### Voice
- SIP/WebRTC endpoints: Configure STUN/TURN if applicable.
- IVR/Media: Play prompts, collect DTMF, record sessions.
- Compliance: Consent capture, retention policies, and encryption.

Configuration checklist:
- Validate endpoint reachability and media paths.
- Implement consent and compliance checks before call initiation.
- Provide graceful fallbacks when media fails.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Implementing Custom Handlers
- Interface: Define a handler contract per channel with methods for inbound processing and outbound composition.
- Context: Receive enriched context including phone number, channel, message type, and conversation state.
- Idempotency: Ensure handlers are idempotent to tolerate retries and duplicates.

Implementation steps:
- Register handlers with the router keyed by channel and phone number patterns.
- Validate inputs and reject malformed payloads early.
- Emit telemetry and metrics for observability.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Sending Outbound Communications
- Build payload using SDK abstractions; let adapters handle provider specifics.
- Route via the router to ensure correct adapter selection.
- Track status and update conversation state upon delivery or failure.

Error handling patterns:
- Transient errors: Retry with exponential backoff and jitter.
- Permanent errors: Fail fast, log details, and alert operators.
- Partial failures: Compensating actions (e.g., cancel scheduled follow-ups).

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Dependency Analysis
High-level dependencies among components:
- Adapters depend on provider SDKs and configuration.
- Router depends on handler registry and phone number normalization utilities.
- Telecom abstraction layer depends on adapters and shared utilities (validation, retries).

```mermaid
graph LR
Router["Router & Dispatcher"] --> HandlerRegistry["Handler Registry"]
Router --> AdapterSelector["Adapter Selector"]
AdapterSelector --> WA["WhatsApp Adapter"]
AdapterSelector --> SMS["SMS Adapter"]
AdapterSelector --> VOICE["Voice Adapter"]
TelecomAbstraction["Telecom Abstraction Layer"] --> AdapterSelector
TelecomAbstraction --> Utils["Validation & Utilities"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Performance Considerations
- Concurrency: Use worker pools for handler execution; bound queue sizes to prevent overload.
- Caching: Cache provider capabilities, templates, and phone number metadata.
- Backpressure: Apply rate limiting at adapters and routers to respect provider quotas.
- Observability: Instrument key metrics (latency, throughput, error rates) and set alerts.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Webhook signature verification failures: Verify secrets and timestamps; ensure clock sync.
- Template rendering errors: Validate variable presence and locales; check template versions.
- Delivery failures: Inspect delivery reports; adjust retry policies and content formatting.
- Call setup failures: Check media connectivity, firewall rules, and provider account status.

Debugging tips:
- Correlate events using conversation IDs and provider message IDs.
- Log sanitized payloads and trace spans across adapters and handlers.
- Use canary numbers and sandbox environments for safe testing.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Conclusion
By adopting the layered architecture and following the channel-specific configurations, error handling patterns, and operational best practices outlined here, you can build a robust AgentDuet SDK integration that reliably handles WhatsApp, SMS, and Voice communications. Focus on normalization, idempotency, observability, and compliance to ensure consistent performance and maintainability.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Testing Approaches
- Unit tests: Validate handler logic, payload transformations, and error mappings.
- Integration tests: Mock provider responses and assert end-to-end flows.
- Contract tests: Verify webhook schemas and adapter interfaces.
- Chaos tests: Simulate provider outages and network partitions to validate resilience.

[No sources needed since this section provides general guidance]

### Platform-Specific Considerations
- iOS/Android: Respect OS restrictions on background tasks and media permissions.
- Web: Handle CORS, secure headers, and browser media constraints.
- Server: Harden secrets management, enforce TLS, and isolate worker processes.

[No sources needed since this section provides general guidance]