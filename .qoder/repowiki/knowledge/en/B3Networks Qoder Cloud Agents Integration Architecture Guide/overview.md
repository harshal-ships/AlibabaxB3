# B3Networks Qoder Cloud Agents Integration Architecture Guide — Overview

This repository is a documentation-only project: a single standalone HTML specification, `B3Networks Qoder Integration Architecture.html` (Alibaba Cloud International, November 2026), describing how B3Networks connects its AgentDuet telecom access layer to Alibaba Cloud's Qoder Cloud Agents in **Forward Mode**. There is no executable source code.

## Purpose

Move the agent runtime from B3Networks' self-hosted Host Agent to Qoder Cloud Agents' managed execution, while keeping AgentDuet as the telecom access plane. The Host Agent is reduced to a **Backend Server** integration service containing: AgentDuet SDK Adapter, Identity & Session Mapper, Forward Client, Tool Handlers, Token Manager and Admin Module.

## Channel scope (project rule)

- **In scope**: WhatsApp (`WA`) messaging and Virtual Number / Telco Voice (`TELCO`) calls, via the `agentduet==1.1.0b13` Python SDK.
- **Out of scope**: DDUET / BaChat (`DDUET`, `SendDduetMessage` and related SDK surface) — excluded from this integration even though the SDK supports it. There is no SMS channel.

## Channel patterns

| Pattern | Channel | Mechanism |
|---|---|---|
| Direct Conversation | WhatsApp text | Backend Server posts `user.message` to a Forward Session, delivers `agent.message` via `SendWAMessage` |
| Realtime Conversation (Beta) | Telco voice | PCM16 audio relayed between the AgentDuet call and the Forward Realtime WSS API |
| Task Delegation | Telco voice | A chosen realtime voice model (e.g. via AgentDuet `VoiceAgent`) handles the call; lookup/transaction tasks go to Cloud Agents through tool calls |
| Agent-Initiated Outreach | WhatsApp | Agent calls a `type: custom` tool; Backend Server opens an AgentDuet session and sends the message |

## Document sections

01 Solution Overview · 02 Integration Scope · 03 Authentication · 04 Resource Model & Multi-User Design · 05 Message Flow · 06 Tool Integration · 07 Session States · 08 Observability/Audit/Reconciliation · 09 Usage Audit with Hooks · 10 File Q&A · 11 Voice Conversations · 12 API Reference · 13 Enterprise Pilot Scope · 14 References.

## Verified external references

- AgentDuet SDK: https://pypi.org/project/agentduet/1.1.0b13/
- Qoder Forward Mode: https://docs.qoder.com/cloud-agents/api/forward/overview
- Authentication (PAT / SA Key / SAT): https://docs.qoder.com/cloud-agents/api/conventions/authentication
- Tools: https://docs.qoder.com/cloud-agents/tools · Vaults: https://docs.qoder.com/cloud-agents/vaults