# Component Architecture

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

## Introduction

This document provides a comprehensive analysis of the component architecture for the B3Networks Qoder Cloud Agents integration system. The system implements a service-oriented architecture pattern with event-driven communication via Server-Sent Events (SSE), connecting AgentDuet telecom services to Qoder Cloud Agents in Forward Mode.

The architecture follows a multi-user design where each end user is represented by an Identity, and conversations are managed through Sessions. The Backend Server acts as the integration layer, handling authentication, session management, tool execution, and bidirectional communication between AgentDuet channels and Qoder Cloud Agents.

## Project Structure

The system is organized into distinct components within the Backend Server, each with specific responsibilities:

```mermaid
graph TB
subgraph "Backend Server"
ADAPTER["AgentDuet SDK Adapter"]
MAPPER["Identity & Session Mapper"]
CLIENT["Forward Client"]
HANDLERS["Tool Handlers"]
TOKEN["Token Manager"]
ADMIN["Admin Module"]
end
subgraph "External Systems"
AGENTDUET["AgentDuet"]
QODER["Qoder Cloud Agents"]
SECRETS["Secrets Store"]
BUSINESS["Business Systems"]
end
ADAPTER --> MAPPER
MAPPER --> CLIENT
CLIENT --> QODER
HANDLERS --> BUSINESS
TOKEN --> SECRETS
ADMIN --> QODER
ADAPTER --> AGENTDUET
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Core Components

### Service-Oriented Architecture Pattern

The system implements a clear separation of concerns with each component serving a specific business function:

1. **AgentDuet SDK Adapter**: Handles telecom channel integration
2. **Identity & Session Mapper**: Manages user and conversation state mapping
3. **Forward Client**: Communicates with Qoder Cloud Agents
4. **Tool Handlers**: Executes business logic and external API calls
5. **Token Manager**: Manages authentication and authorization
6. **Admin Module**: Provides administrative functionality

### Event-Driven Communication via SSE

The system uses Server-Sent Events (SSE) for real-time communication between the Backend Server and Qoder Cloud Agents, enabling:
- Real-time message delivery
- Voice conversation streaming
- Tool execution events
- Status updates and progress tracking

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Architecture Overview

The overall architecture follows a layered approach with clear boundaries between components:

```mermaid
sequenceDiagram
participant Channel as "Channel (WhatsApp/Telco)"
participant ADAPTER as "AgentDuet SDK Adapter"
participant MAPPER as "Identity & Session Mapper"
participant CLIENT as "Forward Client"
participant QODER as "Qoder Cloud Agents"
participant HANDLERS as "Tool Handlers"
Channel->>ADAPTER : Inbound Message
ADAPTER->>MAPPER : Resolve identity_id, session_id
MAPPER->>CLIENT : Create/Get Session
CLIENT->>QODER : user.message event
QODER-->>CLIENT : agent.message event
CLIENT->>HANDLERS : Execute custom tools if needed
HANDLERS-->>CLIENT : Tool results
CLIENT-->>ADAPTER : Response message
ADAPTER-->>Channel : Deliver reply
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Detailed Component Analysis

### AgentDuet SDK Adapter

**Responsibilities:**
- Handle inbound sessions from AgentDuet
- Manage text reply delivery through AgentDuet SDK
- Relay audio between AgentDuet calls and Qoder Realtime API
- Manage SessionManager and Session lifecycle

**Interfaces:**
- AgentDuet SDK integration
- Session management APIs
- Audio stream handling

**Key Functions:**
- `handle_inbound_session()`: Process incoming messages from channels
- `send_reply()`: Deliver responses back through AgentDuet
- `relay_audio()`: Stream audio between call and realtime API

```mermaid
classDiagram
class AgentDuetSDKAdapter {
+SessionManager session_manager
+handle_inbound_session(message) void
+send_reply(session_id, text) void
+relay_audio(call_id, audio_stream) void
-validate_session(session) bool
-format_message(text) string
}
class SessionManager {
+create_session(user_id) Session
+get_session(session_id) Session
+delete_session(session_id) void
+list_sessions(user_id) Session[]
}
AgentDuetSDKAdapter --> SessionManager : "uses"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Identity & Session Mapper

**Responsibilities:**
- Map end-user identifiers to Qoder Identity IDs
- Track conversation-to-session mappings
- Maintain session state and lifecycle
- Provide lookup services for session context

**Data Structures:**
- User Identity Mapping: `external_id → identity_id`
- Conversation Mapping: `conversation → session_id`
- Session State: Active, Idle, Terminated

**Key Operations:**
- `resolve_identity(external_id)`: Get Qoder identity for external user
- `get_or_create_session(conversation_id)`: Retrieve or create session
- `update_session_state(session_id, state)`: Update session status

```mermaid
flowchart TD
Start([Inbound Request]) --> CheckCache["Check Local Cache"]
CheckCache --> CacheHit{"Cache Hit?"}
CacheHit --> |Yes| ReturnMapped["Return Mapped IDs"]
CacheHit --> |No| QueryStore["Query Mapping Store"]
QueryStore --> StoreHit{"Store Hit?"}
StoreHit --> |Yes| UpdateCache["Update Cache"]
StoreHit --> |No| CreateMapping["Create New Mapping"]
CreateMapping --> SaveStore["Save to Store"]
UpdateCache --> ReturnMapped
SaveStore --> ReturnMapped
ReturnMapped --> End([Process Complete])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Forward Client

**Responsibilities:**
- Create and manage sessions with Qoder Cloud Agents
- Consume SSE event streams
- Handle retry logic with exponential backoff
- Manage authentication tokens per session

**Communication Patterns:**
- REST API for session management
- SSE for real-time event consumption
- WebSocket for voice conversations (beta)

**Error Handling:**
- Connection retry with exponential backoff
- Token refresh mechanisms
- Graceful degradation for network failures

```mermaid
sequenceDiagram
participant Client as "Forward Client"
participant Gateway as "Forward API Gateway"
participant SSE as "SSE Stream"
Client->>Gateway : POST /sessions (with Identity SAT)
Gateway-->>Client : 201 Created (session_id)
Client->>SSE : Connect to SSE stream
SSE-->>Client : agent.message events
SSE-->>Client : agent.custom_tool_use events
Client->>Gateway : POST /sessions/{id}/events (tool results)
SSE-->>Client : session.status_idle (end_turn)
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Tool Handlers

**Responsibilities:**
- Execute custom tools defined in templates
- Call B3Networks internal APIs
- Manage AgentDuet session actions
- Handle tool result processing and validation

**Supported Tools:**
- Business API integrations (CRM, Orders, etc.)
- AgentDuet session management operations
- Custom business logic handlers

**Tool Execution Flow:**
1. Receive `agent.custom_tool_use` event
2. Validate tool parameters
3. Execute corresponding handler
4. Process and validate results
5. Send `user.custom_tool_result` back to Qoder

```mermaid
flowchart TD
Event["agent.custom_tool_use Event"] --> Validate["Validate Tool Parameters"]
Validate --> Valid{"Valid?"}
Valid --> |No| Error["Return Error Result"]
Valid --> |Yes| Dispatch["Dispatch to Handler"]
Dispatch --> Handler["Execute Business Logic"]
Handler --> Process["Process Results"]
Process --> ValidateResult["Validate Output Schema"]
ValidateResult --> ValidResult{"Valid?"}
ValidResult --> |No| FormatError["Format Error Response"]
ValidResult --> |Yes| SendResult["Send user.custom_tool_result"]
FormatError --> SendError["Send Error Result"]
SendResult --> Complete["Complete"]
SendError --> Complete
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Token Manager

**Responsibilities:**
- Retrieve SA Key from secrets store
- Issue Administrator SAT for admin operations
- Issue Identity SAT for user sessions
- Cache and refresh tokens automatically

**Token Types:**
- **Administrator SAT**: For Templates, Identities, and Usage APIs (up to 12 hours)
- **Identity SAT**: For individual user sessions (1 second to 12 hours)

**Security Features:**
- Secure storage of SA Key
- Automatic token rotation
- Scope-based access control

```mermaid
stateDiagram-v2
[*] --> Initialized
Initialized --> SAKeyLoaded : "Load SA Key"
SAKeyLoaded --> AdminSATReady : "Exchange for Admin SAT"
SAKeyLoaded --> IdentitySATReady : "Generate Identity SAT"
AdminSATReady --> AdminSATExpired : "Token expires"
IdentitySATReady --> IdentitySATExpired : "Token expires"
AdminSATExpired --> AdminSATReady : "Refresh"
IdentitySATExpired --> IdentitySATReady : "Regenerate"
AdminSATReady --> [*] : "Shutdown"
IdentitySATReady --> [*] : "Shutdown"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Admin Module

**Responsibilities:**
- Template management and configuration
- Identity lifecycle management
- Usage monitoring and reporting
- System administration tasks

**Administrative Operations:**
- Create, update, delete templates
- Manage user identities
- Monitor usage metrics
- Configure system settings

**Integration Points:**
- Qoder Admin APIs
- Usage aggregation services
- Configuration management

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Dependency Analysis

The component dependencies follow a clear hierarchy with minimal coupling:

```mermaid
graph TD
ADAPTER["AgentDuet SDK Adapter"] --> MAPPER["Identity & Session Mapper"]
ADAPTER --> CLIENT["Forward Client"]
MAPPER --> CLIENT
CLIENT --> HANDLERS["Tool Handlers"]
CLIENT --> TOKEN["Token Manager"]
HANDLERS --> TOKEN
ADMIN["Admin Module"] --> TOKEN
ADMIN --> CLIENT
subgraph External Dependencies
AGENTDUET["AgentDuet SDK"]
QODER_API["Qoder Cloud Agents API"]
SECRETS["Secrets Store"]
BUSINESS_APIS["Business Systems APIs"]
end
ADAPTER --> AGENTDUET
CLIENT --> QODER_API
TOKEN --> SECRETS
HANDLERS --> BUSINESS_APIS
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Performance Considerations

### Scalability Patterns
- **Stateless Design**: Components maintain minimal state for horizontal scaling
- **Connection Pooling**: Efficient reuse of connections to external services
- **Caching Strategy**: Local caching for identity mappings and frequently accessed data

### Resource Management
- **Memory Efficiency**: Proper cleanup of session resources
- **Connection Limits**: Rate limiting for external API calls
- **Timeout Handling**: Configurable timeouts for all external interactions

### Monitoring and Observability
- **Metrics Collection**: Track component performance and resource usage
- **Logging Strategy**: Structured logging for debugging and auditing
- **Health Checks**: Component health monitoring endpoints

## Troubleshooting Guide

### Common Issues and Solutions

**Authentication Failures:**
- Verify SA Key configuration in secrets store
- Check token expiration and refresh mechanisms
- Validate scope permissions for both Administrator and Identity SATs

**Session Management Issues:**
- Clear stale session mappings in cache
- Verify identity-to-session correlation
- Check SSE connection stability

**Tool Execution Problems:**
- Validate tool parameter schemas
- Check business API connectivity
- Review error handling and retry logic

**Performance Bottlenecks:**
- Monitor SSE connection pool utilization
- Check external API response times
- Analyze memory usage patterns

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Conclusion

The B3Networks Qoder Cloud Agents integration implements a robust, scalable architecture that effectively bridges telecom channels with AI-powered agent capabilities. The service-oriented design with clear component boundaries enables independent scaling and maintenance of each functional area.

Key architectural strengths include:
- **Clear Separation of Concerns**: Each component has well-defined responsibilities
- **Event-Driven Communication**: SSE enables real-time interaction patterns
- **Robust Authentication**: Multi-layered security with short-lived tokens
- **Scalable Design**: Stateless components support horizontal scaling
- **Comprehensive Error Handling**: Resilient failure recovery mechanisms

This architecture provides a solid foundation for enterprise-grade AI agent integration while maintaining flexibility for future enhancements and additional channel support.