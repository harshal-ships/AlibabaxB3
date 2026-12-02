# Handoff — b3-qoder-backend live-debugging session (2026-12-02)

Purpose: continue bug resolution in a fresh chat. Read this fully before touching code.

## Project & scope
- Repo: `/Users/harshal/alibabaxb3/b3-qoder-backend` (Python 3.12, uv, hatchling, src-layout).
- Single FastAPI process bridging AgentDuet channels (WhatsApp text + TELCO voice ONLY) to Qoder Cloud Agents Forward API (REST + SSE) and Realtime WSS (beta).
- Run: `uv run alembic upgrade head` then `uv run b3-backend` (port 8080).
- Gates — ALL must be green before shipping:
  ```
  uv run pytest -q      # currently 212 passed, 2 skipped
  uv run ruff check .   # clean
  uv run pyright        # 0 errors
  ```

## HARD constraints (user rules)
1. NEVER read `.env` (live secrets). Use `.env.example` / `Settings` model; ask the user to confirm values or run checks themselves.
2. Never output CODE_EDIT_BLOCK-style code dumps to the user unless asked.
3. Respond in en-us. Keep replies concise.
4. Scope is WhatsApp + TELCO voice only (DDUET chat intentionally ignored).
5. Verify API contracts against official docs (docs.qoder.com, docs.agentduet.com) before changing wire formats — guesses caused most bugs below.

## Current environment (local dev)
- `ENVIRONMENT=local`, `QODER_PAT=pt-…` set, `QODER_SA_KEY` empty → PAT mode (warning at startup; per-Identity isolation disabled; revoke() rejected). SA Key expected from Luk; when set it takes precedence automatically.
- `QODER_MODEL=qmodel_latest` (account has NO `ultimate`), `QODER_ENVIRONMENT_ID=env_00x8olwnmhmv556paoco`.
- `QODER_REALTIME_VOICE` must be a preset: longanqian (default), longanlingxin, longanlingxi, longanxiaoxin, longanlufeng — or empty. Startup validator enforces this.
- AgentDuet creds from Luk are in `.env` (do not read it).

## Bugs fixed this session (all with regression tests)
1. **400 invalid_voice on call** — voice was `alloy` (OpenAI-style, invalid). Fix: `config.py` `_voice_preset` before-validator (empty→None; non-preset→startup ValueError). Presets verified vs create-conversation docs. Tests: `test_config.py`.
2. **Silent voice call (no audio either way)** — `forward/realtime.py` guessed the frame shape. Real contract: EVERY frame both directions = `{"version":"voice.realtime.v1","type":…,"payload":{…}}`. Server rejected top-level-field frames with non-fatal `error` events that the downlink ignored. Fix: `RealtimeConnection.send(kind, payload)` envelope; `payload()` helper; close handshake matches `payload.request_id`; playback receipts started/ended/cancelled echo top-level `work_id`/`announcement_id`; `voice/call_relay.py` reads `payload.audio`/`payload.role/text` and LOGS `error` frames. Tests: `test_realtime_client.py`, `test_call_relay.py`.
3. **WA text skipped ("no text body")** — AgentDuet `IncomingMessage.payload` is the FULL Meta webhook envelope `{object, entry[].changes[].value.messages[]}`, not a bare message node. Fix: `telecom/adapter.py` `_wa_text` + `_first_wa_message` unwrap; bare nodes still accepted; status-only/media skip and ack done. Skip log now includes payload type+keys. Tests: `test_whatsapp_adapter.py` (`_envelope` helper).
4. **WA turn completed, no reply, no error** — with `event_deltas[]=agent.message`, `event_start`/`event_delta` frames carry the SAME id as the final complete `agent.message`. Dedup marked the id done on the first delta → final message permanently skipped → empty reply → `if reply:` sent nothing. Fix: `forward/sse.py` `_TRANSIENT_TYPES` (event_start, event_delta, legacy agent.message_start/content_block_*/message_delta/message_stop) bypass dedup claim/mark_done AND cursor advance in `_process`. Also added adapter logs: warning on empty reply, info on successful send incl. `response_content`. Test: `test_turn_service.py::test_delta_frames_do_not_poison_dedup_of_final_message`.
5. **WA reply accepted but never delivered** — sender address is a business-scoped ID `IN.2099856304208917`; it was sent in the Cloud-API `to` field. AgentDuet team guidance: phone numbers → `to`, business-scoped IDs → `recipient`. Fix: `_send_reply` picks field by `address.lstrip("+").isdigit()`. Test: `test_business_scoped_id_uses_recipient_field`. **Live-verified 2026-12-02 11:29**: 5 replies sent, each with a Meta `wamid.` in `response=`; Meta docs confirm `recipient` = BSUID path (the `IN.` prefix is the country).
6. **SSE ReadTimeout mid-turn (log 11:30:38 / 11:30:46)** — `app.py` builds one `httpx.AsyncClient()` with the DEFAULT 5s read timeout; it applied to the long-lived SSE stream, so every quiet model call (>5s without a frame) tore the stream down and reconnected (lossless via cursor/gap-fill, but +2–7s latency and warning noise). Fix: `ForwardClient(stream ... timeout=httpx.Timeout(5.0, read=sse_read_timeout))`; new setting `FORWARD_SSE_READ_TIMEOUT_SECONDS` (default 120, floor 30) wired in `app.py`. Tests: `test_stream_relaxes_only_the_read_timeout`, `test_config.py`.
7. **WA send `REMOTE_ERROR inbox.BadRequest 'Meta: Invalid message parameter'` (log 11:32:01–09)** — one reply rejected by Meta after four short ones succeeded; same recipient/conversation, so the only variable is the text. Most likely >4096 chars (Meta text.body maximum, verified in text-messages docs) — NOT confirmed, the old log did not record the text. Fix: `adapter.py` `_split_text` splits replies > `WA_TEXT_MAX_CHARS=4096` on line boundaries into sequential messages (`wa-reply-<id>-1`, `-2`, … each its own dedup key); whitespace-only replies treated as empty; failure log now carries `chars=` + 120-char preview and the back-pressure warning carries `error_content`. Tests: `test_overlong_reply_is_split_into_wa_sized_messages`, `test_split_text_keeps_content_and_bounds`, `test_provider_rejection_logs_length_and_content`. **NOT yet live-verified.**

Earlier same-day (already closed): senior-review P0/P1/P2 fixes (TaskGroup containment per message/call, SAT exchange grant_type/audience, cursor seeding from submit id + prompt consumer.stop, requires_action history recovery, per-identity locks + revoke race, pagination/transport-retry/4MB cap, WS-401 SAT invalidation, WeakValueDictionary locks, SERVER_DRAINING/REMOTE_ERROR/TransportError send retries, reconciler template cache, top-level session.usage.total_credits). Local-only QODER_PAT support (config gate + TokenManager fallback + revoke rejection).

## Live-verified status
- Voice: two-way audio + transcripts working (after fixes 1–2).
- WA: inbound parse + turn + reply DELIVERED (fix 5 verified; wamid per reply). One provider 400 on a later reply (fix 7) pending retest.
- SSE: no more ReadTimeout churn expected after fix 6 — pending retest.
- Usage reconciler: hourly, 0 mismatches. Admin API + bearer auth OK. Crash containment proven live.

## Open items (next chat)
1. **Retest WA after fixes 6–7** (restart server): send `hi` → expect no `SSE error … ReadTimeout` lines on a slow answer; ask something that produces a LONG answer → expect `WA reply sent … (client_msg_id=wa-reply-…-1 chars=4096 …)` then `-2`. If a reply is still rejected, the new `WA send … rejected (chars=N preview=…)` line tells us whether it is length or content — share with Luk if content looks valid.
2. REMOTE_ERROR retry: still retried 3× with backoff (kept from the senior-review decision); for a Meta 400 that is ~7s wasted then terminal. Consider making `inbox.BadRequest` non-retryable once we see it in the wild again.
3. Pilot backlog: two-customer isolation test; custom tools need `BUSINESS_API_BASE_URL`+token; SA Key swap when Luk delivers; concurrency soak via `/metrics`.
4. Optional discussed, NOT built: agent-initiated hangup (phrase heuristic), cross-channel identity unification (WA `IN.…` vs TELCO `+65…` create separate Identities), per-channel models, WA media support.

## Pitfalls for the next model (do not re-break)
- respx: re-calling `respx.get/post(same url)` returns the SAME route but CLEARS its mock → empty 200 bodies. Capture routes at creation.
- pyright: `# pyright: ignore[reportCallIssue]` goes ON the `_env_file=None,` parameter line, not the `Settings(` line.
- Test `DictSecrets` must raise `SecretNotFoundError` (not KeyError) for missing/empty — mirrors EnvSecretsProvider.
- Settings int-Literal fields need str→int before-validators (env values arrive as strings).
- Never dedup/advance cursor on transient SSE frames (see fix 4). Cursor CAS + claim→handle→done→advance ordering is a locked invariant.
- Realtime frames: envelope + payload nesting everywhere; only longan* voices; PAT works on Forward/Realtime business APIs but NOT on token issuance endpoints.
- httpx: a client's timeout applies to SSE streams too; never stream on a 5s-default client (fix 6). respx exposes it as `request.extensions["timeout"]`.
- WA text.body max 4096 chars (Meta); a provider 400 arrives as `REMOTE_ERROR` with `inbox.BadRequest` in `error_content`, not as `INVALID_REQUEST`.
- Logging: stdlib `logging.getLogger(__name__)`, %-style args; structlog contextvars bind call_id/external_id/identity_id/session_id.
- Tests: in-memory SQLite (StaticPool), respx + httpx.AsyncClient, real local websockets servers for WS legs, zero-delay retry tuples, fakes mirror real SDK contracts (FakeTurn/FakeCall/FakeTokens/FakeAdmin).

## Key files
- `src/b3_backend/config.py` — Settings + validators (voice presets, PAT local-only gate)
- `src/b3_backend/forward/realtime.py` — WSS client (envelope, receipts, close)
- `src/b3_backend/voice/call_relay.py` — call↔realtime relay (payload parsing, error logging, resampling)
- `src/b3_backend/forward/sse.py` — durable SSE consumer (_TRANSIENT_TYPES!)
- `src/b3_backend/forward/turn.py` — one-turn orchestration (_ReplyCollector)
- `src/b3_backend/telecom/adapter.py` — WA/TELCO intake (_wa_text envelope, recipient/to, send retries)
- `src/b3_backend/tokens/manager.py` — SAT/PAT token flows
- Tests mirror these under `tests/unit/`.