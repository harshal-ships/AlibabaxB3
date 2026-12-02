# Unique Setup and Commands

No build/test/run commands exist in this repository (documentation-only HTML spec). The commands below are the setup contract the spec and the verified SDK docs prescribe for the implementation.

## Installation (Backend Server)

```bash
# Python 3.12+ required
pip install agentduet==1.1.0b13            # AgentDuet SDK (WA + TELCO in scope)
pip install qca-sdk                        # Qoder Forward client (pin version)
# Optional voice-model adapters (Task Delegation pattern):
pip install --pre "agentduet-adapters[gemini]"   # production: one provider
pip install "agentduet[adapters]"                # experimentation: all providers
```

## Environment variables

```bash
# AgentDuet (from agentduet.com)
export AGENTDUET_API_KEY="..."
export AGENTDUET_CONNECTOR_UUID="..."
export AGENTDUET_BASE_URL="..."        # optional endpoint override

# Qoder (region-matched endpoints)
export QODER_SA_KEY="..."              # from secrets store; never in code/logs
export QODER_API_BASE_URL="https://api.qoder.com"
export QODER_OPENAPI_BASE_URL="https://openapi.qoder.sh"
export QODER_PAT="pt-..."              # dev/testing only
```

## Token exchange (Administrator SAT)

```bash
curl -s "$QODER_OPENAPI_BASE_URL/api/v1/serviceToken/exchange" \
  -H "Authorization: Bearer $QODER_SA_KEY" -H 'Content-Type: application/json' \
  -d '{"grant_type":"client_credentials","audience":"qoder","scope":"qca.access forward.access","ttl_seconds":43200}'
```

SAT max TTL 43200 s (12 h); expired SATs cannot be refreshed — exchange again. An SAT with both scopes has administrator access to Forward resources: server-side only.

## AgentDuet SDK startup contract

```python
config = SessionManagerConfig.create(api_key=..., connector_uuid=...,
                                     call_audio=CallAudioConfig(sample_rate=16000))
async with SessionManager(config) as sm:   # __aenter__ CONNECTS
    # register @sm.on_incoming_call / @sm.on_incoming_message here
    await sm.run_forever()                 # start() alone only begins delivery
```

Pitfalls verified against the real SDK: `start()` does not connect; claim calls within 10 s (`process_call`); reuse `msg.session_id or new_session_id()`; echo `conversation`, never build it; retry sends with the same `client_msg_id`; `RequestTimeoutError` is not a `TransportError` subclass. Verify third-party lifecycle/payload contracts against the installed package source before wiring; mock-only tests do not prove SDK integration correctness.

## Scope reminders

- WhatsApp (`WA`) + Telco voice (`TELCO`) only. Do not use DDUET / BaChat APIs (`SendDduetMessage`, `msg.dduet`, DDUET media/function-call/handover).
- The SDK has no SMS channel, no webhooks and no number-provisioning API.