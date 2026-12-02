# Message Processing & Communication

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

This document provides comprehensive technical documentation for the B3Networks Qoder Integration system's message processing and communication capabilities. The system integrates telecom operations through AgentDuet SDK with AI processing via Qoder Cloud Agents, supporting multiple communication channels including WhatsApp, SMS, and voice conversations.

The architecture implements a sophisticated message routing system that handles text messages across different channels, real-time audio relay for voice conversations, and event streaming using Server-Sent Events (SSE) for real-time updates and progress tracking. The system includes robust error handling, message transformation between telecom formats and AI agent formats, and performance optimization features.

## Project Structure

The B3Networks Qoder Integration follows a layered architecture with clear separation of concerns:

```mermaid
graph TB
subgraph "Communication Channels"
WA[WhatsApp Channel]
SMS[SMS Channel]
VOICE[Voice Channel]
end
subgraph "Message Processing Layer"
MRF[Message Routing Framework]
MTF[Message Transformation Engine]
EQ[Event Queue]
end
subgraph "Core Services"
AG[AgentDuet SDK]
QA[Qoder Cloud Agents]
SSE[Event Streaming Service]
end
subgraph "Data Layer"
DB[(Session Storage)]
MQ[(Message Queue)]
LOG[(Audit Logs)]
end
WA --> MRF
SMS --> MRF
VOICE --> MRF
MRF --> MTF
MTF --> EQ
EQ --> AG
AG --> QA
QA --> SSE
SSE --> DB
EQ --> LOG
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

## Core Components

### Message Routing Framework

The Message Routing Framework serves as the central hub for directing incoming messages from various channels to appropriate processing pipelines. It handles protocol conversion, message validation, and load balancing across available processors.

Key responsibilities include:
- Protocol adaptation for WhatsApp, SMS, and voice channels
- Message format normalization
- Priority-based routing decisions
- Load distribution across processing instances

### Message Transformation Engine

The transformation engine converts messages between telecom-specific formats and AI agent-compatible formats. It ensures semantic equivalence while adapting to channel-specific constraints and capabilities.

Processing pipeline:
1. **Input Validation**: Verify message format and content requirements
2. **Protocol Conversion**: Transform telecom protocols to internal representation
3. **Semantic Normalization**: Standardize message structure and metadata
4. **AI Format Generation**: Create agent-compatible message objects
5. **Output Formatting**: Convert responses back to channel-specific formats

### Event Streaming Service

The SSE-based event streaming service provides real-time updates for message processing status, progress tracking, and system events. It maintains persistent connections for live monitoring and debugging capabilities.

Features:
- Real-time event broadcasting
- Connection management and recovery
- Event filtering and subscription
- Performance metrics streaming

**Section sources**
- [B3Networks Qoder Integration Architecture.html:150-300](file://B3Networks Qoder Integration Architecture.html#L150-L300)

## Architecture Overview

The system architecture implements a microservices pattern with clear boundaries between communication channels, processing logic, and AI integration layers.

```mermaid
sequenceDiagram
participant Client as "Client Device"
participant Channel as "Channel Adapter"
participant Router as "Message Router"
participant Transformer as "Message Transformer"
participant Agent as "Qoder Cloud Agent"
participant Stream as "Event Stream"
Client->>Channel : Incoming Message
Channel->>Router : Normalized Message
Router->>Transformer : Route Decision
Transformer->>Agent : AI Request
Agent-->>Transformer : AI Response
Transformer-->>Router : Formatted Response
Router-->>Channel : Channel-Specific Format
Channel-->>Client : Delivered Message
Agent->>Stream : Progress Events
Stream-->>Client : Real-time Updates
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:200-400](file://B3Networks Qoder Integration Architecture.html#L200-L400)

### Voice Conversation Architecture

The voice conversation system implements real-time audio relay with speech processing capabilities:

```mermaid
flowchart TD
Start([Call Initiated]) --> CreateConv["Create Conversation"]
CreateConv --> ConnectWS["Establish WebSocket"]
ConnectWS --> AudioRelay["Audio Relay Active"]
AudioRelay --> SpeechDetect{"Speech Detected?"}
SpeechDetect --> |Yes| ProcessSpeech["Process Speech Input"]
SpeechDetect --> |No| MonitorAudio["Monitor Audio Stream"]
ProcessSpeech --> AIRequest["Send to AI Agent"]
AIRequest --> GenerateResponse["Generate Audio Response"]
GenerateResponse --> PlayAudio["Play Audio Output"]
PlayAudio --> Continue{"Call Active?"}
Continue --> |Yes| AudioRelay
Continue --> |No| EndCall["End Call"]
MonitorAudio --> Continue
EndCall --> Cleanup["Cleanup Resources"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:300-500](file://B3Networks Qoder Integration Architecture.html#L300-L500)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-600](file://B3Networks Qoder Integration Architecture.html#L200-L600)

## Detailed Component Analysis

### Text Message Handling System

#### WhatsApp Channel Processing

The WhatsApp channel implementation handles rich media messages, text formatting, and delivery receipts. Messages are processed through a standardized pipeline that ensures compatibility with WhatsApp's API constraints.

Processing workflow:
1. **Message Reception**: Receive webhook notifications from WhatsApp Business API
2. **Content Extraction**: Parse message content, attachments, and metadata
3. **Format Conversion**: Convert to internal message format
4. **AI Processing**: Send to Qoder Cloud Agents for intelligent response generation
5. **Response Formatting**: Adapt AI response to WhatsApp message format
6. **Delivery**: Send response through WhatsApp API with delivery tracking

#### SMS Channel Processing

SMS processing focuses on character limitations, encoding support, and carrier compatibility. The system handles Unicode characters, concatenation for long messages, and carrier-specific optimizations.

Key features:
- Character encoding detection and conversion
- Message segmentation for long texts
- Carrier-specific formatting rules
- Delivery status monitoring
- Error handling for failed deliveries

#### Message Transformation Pipeline

```mermaid
classDiagram
class Message {
+string id
+string channel
+string sender
+string recipient
+string content
+map~string,string~ metadata
+datetime timestamp
}
class WhatsAppMessage {
+string messageId
+string type
+array attachments
+boolean delivered
}
class SMSMessage {
+string smsId
+string encoding
+integer parts
+boolean sent
}
class AIMessage {
+string sessionId
+string role
+string content
+array toolCalls
+map~string,string~ context
}
Message <|-- WhatsAppMessage
Message <|-- SMSMessage
Message <|-- AIMessage
class MessageTransformer {
+transformToInternal(message) Message
+transformToExternal(message, channel) Message
+validateMessage(message) boolean
}
MessageTransformer --> Message : "processes"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:400-700](file://B3Networks Qoder Integration Architecture.html#L400-L700)

### Voice Conversation Management

#### Real-time Audio Relay

The voice system implements bidirectional audio streaming with real-time processing capabilities:

```mermaid
stateDiagram-v2
[*] --> Idle
Idle --> Creating : "POST /realtime/conversations"
Creating --> Ready : "201 Created"
Ready --> Connected : "WebSocket Established"
Connected --> Speaking : "audio.append received"
Speaking --> Processing : "speech detected"
Processing --> Responding : "AI response generated"
Responding --> Playing : "audio.delta sent"
Playing --> Speaking : "more input"
Speaking --> Connected : "silence detected"
Connected --> Closing : "connection.close"
Closing --> Closed : "connection.closed"
Closed --> [*]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:500-800](file://B3Networks Qoder Integration Architecture.html#L500-L800)

#### Speech Processing Flow

The speech processing pipeline handles audio input, transcription, AI processing, and audio output generation:

```mermaid
flowchart TD
AudioIn["Audio Input<br/>PCM16 16kHz mono"] --> VAD["Voice Activity Detection"]
VAD --> Transcribe["Speech-to-Text"]
Transcribe --> ContextBuild["Build AI Context"]
ContextBuild --> AICall["Call Qoder Cloud Agent"]
AICall --> ResponseParse["Parse AI Response"]
ResponseParse --> TTS["Text-to-Speech"]
TTS --> AudioOut["Audio Output<br/>PCM16 24kHz mono"]
VAD --> Interrupt{"Interrupt Signal?"}
Interrupt --> |Yes| CancelTTS["Cancel Current TTS"]
CancelTTS --> VAD
Interrupt --> |No| Transcribe
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:600-900](file://B3Networks Qoder Integration Architecture.html#L600-L900)

### Event Streaming Implementation

#### Server-Sent Events Architecture

The SSE implementation provides real-time event streaming for monitoring and debugging purposes:

```mermaid
sequenceDiagram
participant Client as "Monitoring Client"
participant SSE as "SSE Server"
participant EventBus as "Event Bus"
participant Processor as "Message Processor"
Client->>SSE : GET /sessions/{id}/events/stream
SSE->>EventBus : Subscribe to session events
EventBus-->>SSE : Session events
SSE-->>Client : event : user.message\n data : {...}\n\n
SSE-->>Client : event : agent.message\n data : {...}\n\n
SSE-->>Client : event : tool.call\n data : {...}\n\n
Note over Client,SSE : Connection maintained for session duration
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:700-1000](file://B3Networks Qoder Integration Architecture.html#L700-L1000)

#### Event Types and Schema

The system supports various event types for comprehensive monitoring:

| Event Type | Purpose | Data Fields |
|------------|---------|-------------|
| `user.message` | User input received | session_id, content, timestamp |
| `agent.message` | AI response generated | session_id, content, model_usage |
| `tool.call` | Tool execution initiated | tool_name, input_params, session_id |
| `tool.result` | Tool execution completed | tool_name, result, execution_time |
| `session.created` | New session started | session_id, template_id, identity_id |
| `session.ended` | Session terminated | session_id, reason, total_credits |

**Section sources**
- [B3Networks Qoder Integration Architecture.html:700-1200](file://B3Networks Qoder Integration Architecture.html#L700-L1200)

## Dependency Analysis

### External Dependencies

The system relies on several external services and SDKs:

```mermaid
graph LR
subgraph "External Services"
WA_API[WhatsApp Business API]
SMS_GW[SMS Gateway]
QODER[Qoder Cloud Agents]
SPEECH[Speech Services]
end
subgraph "Internal Components"
ROUTER[Message Router]
TRANSFORMER[Message Transformer]
STREAMING[Event Streaming]
STORAGE[Session Storage]
end
WA_API --> ROUTER
SMS_GW --> ROUTER
ROUTER --> TRANSFORMER
TRANSFORMER --> QODER
QODER --> STREAMING
STREAMING --> STORAGE
SPEECH --> TRANSFORMER
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:800-1100](file://B3Networks Qoder Integration Architecture.html#L800-L1100)

### Module Coupling Analysis

The system exhibits low coupling between components through well-defined interfaces:

- **Channel Adapters**: Isolated implementations for each communication channel
- **Message Transformers**: Pluggable transformation strategies
- **Event Handlers**: Modular event processing pipeline
- **Storage Layer**: Abstracted data persistence interface

**Section sources**
- [B3Networks Qoder Integration Architecture.html:800-1200](file://B3Networks Qoder Integration Architecture.html#L800-L1200)

## Performance Considerations

### Message Processing Optimization

The system implements several optimization strategies:

1. **Connection Pooling**: Reuse connections to external APIs
2. **Message Batching**: Group related operations for efficiency
3. **Caching Layer**: Store frequently accessed data
4. **Async Processing**: Non-blocking operations for I/O tasks
5. **Load Balancing**: Distribute work across multiple instances

### Memory Management

- **Streaming Processing**: Handle large messages without loading entirely into memory
- **Resource Cleanup**: Automatic cleanup of temporary resources
- **Garbage Collection**: Optimized object lifecycle management

### Scalability Patterns

- **Horizontal Scaling**: Stateless design enables easy horizontal scaling
- **Queue-Based Processing**: Asynchronous message processing
- **Circuit Breaker Pattern**: Fail-fast for external service dependencies

**Section sources**
- [B3Networks Qoder Integration Architecture.html:900-1300](file://B3Networks Qoder Integration Architecture.html#L900-L1300)

## Troubleshooting Guide

### Common Issues and Solutions

#### Message Delivery Failures

**Symptoms**: Messages not reaching recipients, delivery timeouts
**Diagnosis**: Check channel adapter logs, verify API credentials
**Resolution**: 
- Validate channel configuration
- Check rate limiting and quotas
- Implement retry mechanisms with exponential backoff

#### Voice Connection Issues

**Symptoms**: Audio quality problems, connection drops
**Diagnosis**: Monitor WebSocket health, check network latency
**Resolution**:
- Implement connection reconnection logic
- Optimize audio codec settings
- Add jitter buffer for network instability

#### Event Streaming Problems

**Symptoms**: Missing events, connection interruptions
**Diagnosis**: Review SSE connection logs, check server resource usage
**Resolution**:
- Implement client-side reconnection
- Add heartbeat mechanism
- Monitor server memory and CPU usage

### Monitoring and Logging

The system provides comprehensive logging and monitoring capabilities:

- **Structured Logging**: JSON-formatted logs with correlation IDs
- **Metrics Collection**: Performance metrics and business KPIs
- **Health Checks**: Endpoint availability and dependency status
- **Alerting**: Automated alerts for critical issues

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1000-1400](file://B3Networks Qoder Integration Architecture.html#L1000-L1400)

## Conclusion

The B3Networks Qoder Integration system provides a robust, scalable platform for multi-channel communication with AI-powered intelligence. The architecture successfully separates concerns between communication channels, message processing, and AI integration while maintaining high performance and reliability.

Key achievements include:
- **Multi-Channel Support**: Unified interface for WhatsApp, SMS, and voice communications
- **Real-Time Processing**: Low-latency message handling and voice conversation support
- **Scalable Architecture**: Microservices design enabling horizontal scaling
- **Comprehensive Monitoring**: Full observability through event streaming and logging
- **Enterprise Features**: Audit trails, security controls, and operational visibility

The system's modular design allows for easy extension to additional communication channels and AI capabilities while maintaining backward compatibility and operational stability.