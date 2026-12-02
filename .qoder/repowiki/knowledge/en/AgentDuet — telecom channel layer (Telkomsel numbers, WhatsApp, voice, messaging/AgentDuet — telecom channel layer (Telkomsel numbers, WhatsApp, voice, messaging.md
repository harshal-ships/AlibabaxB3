---
kind: external_dependency
name: AgentDuet — telecom channel layer (Telkomsel numbers, WhatsApp, voice, messaging)
slug: agentduet-telecom-channel-layer-telkomsel-numbers-whatsapp-voice-messaging
category: external_dependency
scope:
    - '**'
---

### What it is
AgentDuet is the telecom/channel layer that owns phone numbers, voice calls, and messaging (WhatsApp). It is explicitly unchanged by the migration — only the AI brain moves off-prem.

### Role in this repo
The Backend Server hosts an AgentDuet SDK Adapter (`src/b3_backend/telecom/adapter.py`) that receives inbound customer messages/calls and forwards them into the Qoder flow. The dependency is pinned to `agentduet==1.1.0b13` in `pyproject.toml`.

### Durable integration shape
- Channels: Telkomsel virtual numbers and WhatsApp.
- Inbound events from AgentDuet are translated by the adapter into Backend Server sessions and forwarded to Qoder; outbound replies go back through the same channel.
- Voice path: AgentDuet connects to the Backend Server's voice relay, which converts PCM16 16 kHz in / 24 kHz out and bridges audio to Qoder's Realtime API (Beta).

Verify exact SDK surface against the AgentDuet package docs.