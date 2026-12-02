# Tech Stack

Documentation-only repository (single HTML spec); the stack below is what the specification prescribes for the implementation.

## Backend Server (B3Networks side)

- **Python 3.12+** (required by the AgentDuet SDK).
- **`agentduet==1.1.0b13`** — AgentDuet Python SDK (PyPI, imported as `agentduet`). Runtime deps: `websockets>=15.0,<16`, `httpx>=0.27,<1`, `abxbus>=2.4,<3` (+ `tzdata` on Windows). Pin the version. Docs: https://pypi.org/project/agentduet/1.1.0b13/
  - In-scope surface: `SessionManager` / `SessionManagerConfig` / `Session` / `Call`, `SendWAMessage`, `Address.telco` / `Address.whatsapp`, `CallAudioConfig`, `TriggerConditionsBuilder`, `VoiceAgent`.
  - Out of scope: DDUET / BaChat surface (`SendDduetMessage`, `msg.dduet`, DDUET media/function-call/handover APIs).
- **`agentduet-adapters`** (optional, Apache-2.0, pre-release): model adapters for `VoiceAgent` — Gemini Live, xAI Grok Voice, Alibaba Qwen-Omni, Amazon Nova Sonic. Production install: `pip install --pre "agentduet-adapters[<provider>]"`; experimentation: `pip install "agentduet[adapters]"`.
- **`qca-sdk`** — Qoder Python SDK; Forward client via `from qca import Forward, ServiceAccountCredential`. Pin the version. Use `event.to_dict(mode="json")` when serializing events.
- Secrets store (B3-chosen) for the SA Key; Mapping Store for `external_id → identity_id` and `conversation → session_id`; B3-side usage ledger.

## Qoder Cloud Agents (managed side)

- Forward API: `https://api.qoder.com/api/v1/forward` (HTTPS + SSE); token exchange at `https://openapi.qoder.sh/api/v1/serviceToken/exchange`.
- Realtime API (Beta): WSS `/realtime?conversation_id=…`; PCM16 16 kHz mono Base64 in (`audio.append`), PCM16 24 kHz mono out (`audio.delta`); ≤60 min per connection; ≤256 KiB client frames.
- Model catalog (includes Qwen series; reference run used `ultimate`), Managed Sandbox (Ubuntu 22.04, built-in tools Bash/Read/Write/…), MCP Connector (Streamable HTTP), Vaults, Memory Store, Files (≤500 MiB per file), Usage Aggregation.
- Credentials: PAT (`pt-…`, dev), SA Key (long-lived, secrets store), SAT (JWT, ≤12 h; Administrator and per-Identity flavors).

## Channels

- WhatsApp Business Account (`Network.WA`) — text via `SendWAMessage` (WhatsApp Cloud API payload, e.g. `api_version="v23.0"`).
- Telkomsel virtual numbers (`Network.TELCO`) — voice; AgentDuet call leg PCM16 at 8/16/24 kHz (`CallAudioConfig.sample_rate`).
- No SMS channel; DDUET / BaChat excluded by project scope.

## Audit tooling

Qoder Hooks (CLI/IDE device-side) registered in `~/.qoder/settings.json` or `.qoder/settings.json`; `command`/`http` handler types; events `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Stop` with JSON on stdin; records shipped to the enterprise log platform.