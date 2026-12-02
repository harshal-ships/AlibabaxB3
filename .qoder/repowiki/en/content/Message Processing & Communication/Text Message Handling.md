# Text Message Handling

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
This document explains how text messages are handled across WhatsApp and SMS channels, focusing on message routing, format transformation between telecom protocols and AI agent formats, and response delivery mechanisms. It also documents integration with the AgentDuet SDK for channel-specific operations such as parsing, validation, and error handling. The goal is to provide a clear view of the end-to-end message lifecycle from receipt through processing to delivery, including retry and failure handling strategies.

## Project Structure
The workspace contains a single architecture document that outlines the integration design. The implementation details referenced here are derived from that document’s descriptions of components, flows, and configuration options.

```mermaid
graph TB
A["B3Networks Qoder Integration Architecture.html"] --> B["Channel Ingestion (WhatsApp/SMS)"]
A --> C["AgentDuet SDK Integration"]
A --> D["Message Router"]
A --> E["Format Transformer"]
A --> F["AI Agent Processing"]
A --> G["Response Delivery"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

## Core Components
- Channel Ingestion Layer
  - WhatsApp Ingestion: Receives inbound messages via the WhatsApp provider, normalizes payloads, and forwards them to the router.
  - SMS Ingestion: Receives inbound messages via SMPP/HTTP endpoints, validates fields, and forwards them to the router.
- AgentDuet SDK Integration
  - Provides channel-specific helpers for parsing, validation, and error mapping.
  - Exposes typed interfaces for sending responses back to channels.
- Message Router
  - Determines destination based on channel metadata, recipient identifiers, and routing rules.
  - Enriches messages with context before invoking the transformer.
- Format Transformer
  - Converts inbound telecom payloads into the AI agent request schema.
  - Converts outbound agent responses into channel-specific wire formats.
- AI Agent Processing
  - Executes business logic using the AI agent model(s).
  - Returns structured responses or errors.
- Response Delivery
  - Maps agent responses to channel-specific delivery APIs.
  - Handles acknowledgements, retries, and status updates.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

## Architecture Overview
The system ingests messages from WhatsApp and SMS, routes them through a central router, transforms them into an AI agent-compatible format, processes them with the AI agent, and delivers responses back to the originating channel.

```mermaid
sequenceDiagram
participant W as "WhatsApp Provider"
participant S as "SMS Provider"
participant IN as "Ingestion Layer"
participant RT as "Message Router"
participant TR as "Format Transformer"
participant AG as "AI Agent"
participant DL as "Delivery Layer"
W->>IN : "Inbound WhatsApp message"
S->>IN : "Inbound SMS message"
IN->>RT : "Normalized payload + channel metadata"
RT->>TR : "Route decision + enriched context"
TR->>AG : "AI agent request (canonical format)"
AG-->>TR : "AI agent response"
TR->>DL : "Channel-specific response payload"
DL-->>W : "Deliver WhatsApp reply"
DL-->>S : "Deliver SMS reply"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

## Detailed Component Analysis

### Message Routing Logic
- Inputs: Channel type, sender/receiver identifiers, message content, timestamps, and optional headers.
- Decision factors:
  - Channel type (WhatsApp vs SMS)
  - Recipient identity and routing rules
  - Feature flags or tenant-level configurations
- Outputs: Target handler or queue for further processing.

```mermaid
flowchart TD
Start(["Receive normalized message"]) --> CheckChannel{"Channel Type?"}
CheckChannel --> |WhatsApp| RouteWA["Apply WhatsApp routing rules"]
CheckChannel --> |SMS| RouteSMS["Apply SMS routing rules"]
RouteWA --> Enrich["Enrich with channel context"]
RouteSMS --> Enrich
Enrich --> Dispatch["Dispatch to transformer/handler"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

### Format Transformation Between Telecom Protocols and AI Agent Formats
- Inbound transformation:
  - Extracts core fields (sender, receiver, body, media references).
  - Normalizes encoding, timestamps, and locale.
  - Produces a canonical AI agent request structure.
- Outbound transformation:
  - Maps agent response fields to channel-specific payloads.
  - Adds required headers, templating markers, or attachment descriptors.

```mermaid
flowchart TD
In["Telecom payload"] --> Parse["Parse and validate fields"]
Parse --> Normalize["Normalize types and formats"]
Normalize --> Canonical["Build AI agent request"]
Canonical --> Process["Send to AI agent"]
Process --> Resp["Receive AI agent response"]
Resp --> MapOut["Map to channel response schema"]
MapOut --> Wire["Wire to channel delivery API"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

### Response Delivery Mechanisms
- WhatsApp:
  - Sends replies via the WhatsApp provider API.
  - Supports text, templates, and media attachments as applicable.
- SMS:
  - Sends replies via SMPP or HTTP endpoint.
  - Handles concatenation and character limits per carrier constraints.

```mermaid
sequenceDiagram
participant TR as "Transformer"
participant WA as "WhatsApp Delivery"
participant SM as "SMS Delivery"
TR->>WA : "WhatsApp response payload"
TR->>SM : "SMS response payload"
WA-->>TR : "Delivery acknowledgement"
SM-->>TR : "Delivery acknowledgement"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

### AgentDuet SDK Integration
- Parsing and Validation:
  - Validates incoming payloads against channel schemas.
  - Enforces required fields and data types.
- Error Mapping:
  - Translates provider errors into standardized error codes.
  - Attaches diagnostic context for observability.
- Sending Responses:
  - Provides typed senders for WhatsApp and SMS.
  - Abstracts transport differences behind a common interface.

```mermaid
classDiagram
class AgentDuetSDK {
+parse(payload) ParsedMessage
+validate(message) ValidationResult
+mapError(providerError) StandardError
+sendWhatsApp(response) DeliveryResult
+sendSMS(response) DeliveryResult
}
class ChannelIngestion {
+handleInbound() void
}
class DeliveryLayer {
+deliver(channel, payload) void
}
ChannelIngestion --> AgentDuetSDK : "uses"
DeliveryLayer --> AgentDuetSDK : "uses"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

### Message Lifecycle: Receipt to Delivery
- Receipt:
  - Ingestion layer receives messages from providers.
  - Performs initial validation and normalization.
- Processing:
  - Router selects the appropriate handler.
  - Transformer converts to AI agent format.
  - AI agent executes business logic.
- Delivery:
  - Transformer maps response to channel format.
  - Delivery layer sends replies and records status.

```mermaid
stateDiagram-v2
[*] --> Received
Received --> Validated : "parse + validate"
Validated --> Routed : "routing decision"
Routed --> Transforming : "format conversion"
Transforming --> Processing : "AI agent call"
Processing --> Delivering : "response mapped"
Delivering --> Delivered : "acknowledgement"
Delivering --> Failed : "delivery error"
Failed --> RetryQueue : "retry policy"
RetryQueue --> Delivering : "retry attempt"
RetryQueue --> DeadLetter : "exhausted retries"
Delivered --> [*]
DeadLetter --> [*]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

### Retry Mechanisms and Failure Handling
- Retry Policy:
  - Configurable backoff strategy for transient failures.
  - Maximum retry attempts and dead-letter routing.
- Failure Handling:
  - Categorization of errors (transient vs permanent).
  - Logging and metrics collection for observability.
- Compensation:
  - Idempotency keys to prevent duplicate deliveries.
  - Status reconciliation with providers when needed.

```mermaid
flowchart TD
Err["Error occurred"] --> Classify{"Transient or Permanent?"}
Classify --> |Transient| Retry["Retry with backoff"]
Classify --> |Permanent| FailPath["Fail fast and log"]
Retry --> MaxRetries{"Max retries reached?"}
MaxRetries --> |No| Retry
MaxRetries --> |Yes| DeadLetter["Move to dead letter"]
FailPath --> End(["End"])
DeadLetter --> End
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

### Practical Examples and Configuration Options
- Message Formats:
  - WhatsApp inbound/outbound structures include sender, receiver, timestamp, and optional media references.
  - SMS inbound/outbound structures include source/destination numbers, text body, and encoding info.
- API Calls:
  - Ingestion endpoints accept provider webhooks or SMPP deliver_sm events.
  - Delivery endpoints invoke provider APIs to send replies.
- Configuration Options:
  - Channel credentials and endpoints.
  - Routing rules by channel, region, or tenant.
  - Retry policies, timeouts, and logging levels.

Note: For exact field names and values, refer to the architecture document’s examples and configuration sections.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

## Dependency Analysis
High-level dependencies among components:

```mermaid
graph LR
WA["WhatsApp Provider"] --> IN["Ingestion Layer"]
SM["SMS Provider"] --> IN
IN --> RT["Message Router"]
RT --> TR["Format Transformer"]
TR --> AG["AI Agent"]
TR --> DL["Delivery Layer"]
DL --> WA
DL --> SM
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

## Performance Considerations
- Throughput:
  - Scale ingestion and delivery layers horizontally.
  - Use asynchronous processing for AI agent calls where possible.
- Latency:
  - Minimize transformations and avoid unnecessary serialization.
  - Cache static routing rules and channel capabilities.
- Reliability:
  - Implement idempotent operations to handle retries safely.
  - Monitor provider rate limits and adjust pacing accordingly.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Common Issues:
  - Invalid payloads: Validate early and return actionable errors.
  - Routing misconfiguration: Verify channel and recipient mappings.
  - Delivery failures: Inspect provider error codes and retry policies.
- Diagnostics:
  - Log correlation IDs across all components.
  - Capture provider request/response envelopes for analysis.
- Recovery:
  - Reprocess failed messages from dead-letter stores.
  - Reconcile delivery statuses with providers periodically.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

## Conclusion
This document outlined the end-to-end handling of text messages across WhatsApp and SMS channels, including routing, transformation, AI agent integration, and delivery. By following the described patterns and leveraging the AgentDuet SDK, teams can implement robust, scalable messaging pipelines with clear error handling and observability.

[No sources needed since this section summarizes without analyzing specific files]