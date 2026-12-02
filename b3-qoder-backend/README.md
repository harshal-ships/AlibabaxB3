# b3-qoder-backend

B3Networks Backend Server: **AgentDuet (WhatsApp + TELCO voice) ↔ Qoder Cloud Agents (Forward Mode)**.

One Python 3.12 process owns the whole pipeline:

- **WhatsApp text turns** — inbound AgentDuet message → Forward Identity/Session mapping →
  `user.message` → SSE consumption → agent reply back to the conversation.
- **TELCO voice** — incoming call → Forward Realtime conversation → bidirectional PCM relay
  (8/16/24 kHz resampling via soxr), interruption handling, reconnect with a new conversation.
- **Custom tools** — `lookup_order`, `search_knowledge_base`, `send_whatsapp_message` resolved
  in-turn against the internal business API, with a crash-safe tool outbox.
- **Business MCP bridge** — the same business API exposed as a permissioned MCP server at
  `/mcp` (Vault `static_bearer` workspace + per-identity tokens).
- **Usage accounting** — `span.model_request_end` increments + `session.usage` snapshots into a
  local ledger, reconciled hourly against the Forward usage API in `Asia/Shanghai` windows.
- **Identity lifecycle** — disable / enable / clear / delete / Identity Config overrides,
  Forward-first with local store + token-cache sync.
- **Observability** — structlog JSON logs with request/turn/call correlation, Prometheus
  `/metrics`, `/healthz`, `/readyz`.

Scope is intentionally **WhatsApp + TELCO only** (DDUET/BaChat are out of scope).

## Layout

```
src/b3_backend/
  app.py            composition root: one TaskGroup, one shutdown path
  config.py         pydantic-settings (env / .env)
  admin/            Admin API client + identity lifecycle orchestration
  tokens/           SA Key -> Administrator SAT / Identity SATs (metadata-only persistence)
  forward/          Forward client, SSE consumer, turn service, realtime WS client
  telecom/          AgentDuet adapter (WhatsApp messages + TELCO calls, dedup leases)
  voice/            call relay + PCM resampling
  tools/            business API client + custom tool executor
  mcp_bridge/       business MCP server (Streamable HTTP)
  store/            SQLAlchemy models + repos (SQLite WAL / Postgres), Alembic migrations
  usage/            ledger recorder + hourly reconciler
  obs/              structlog config, Prometheus registry, ASGI middleware
  http_api/         bearer-guarded /admin/* surface
tests/unit/         no network, no Docker (respx + local WS servers)
deploy/Dockerfile   production image
```

## Quickstart (local)

Full walkthrough (credentials, where to get them, first tests): **[SETUP.md](SETUP.md)**.

```bash
cd b3-qoder-backend
uv sync                          # creates .venv from uv.lock (Python 3.12)
cp .env.example .env             # then fill in the required values below
uv run alembic upgrade head      # create the schema (SQLite by default)
uv run b3-backend                # or: uv run python -m b3_backend
```

Required settings (see `.env.example` for everything):

| Variable | Purpose |
| --- | --- |
| `AGENTDUET_API_KEY` | B3Networks AgentDuet API key |
| `AGENTDUET_CONNECTOR_UUID` | connector handling WhatsApp + TELCO traffic |
| `QODER_SA_KEY` | Qoder Service Account key (exchanged for SATs, never stored) |
| `ADMIN_API_TOKEN` | bearer token for `/admin/*` (≥16 chars; `openssl rand -hex 32`) |
| `QODER_ENVIRONMENT_ID`, `QODER_MODEL` | Template bootstrap (required for turns/calls) |

Optional but common: `DATABASE_URL` (Postgres in prod:
`postgresql+asyncpg://user:pass@host/db`), `B3_BUSINESS_API_BASE_URL` (+ token) to enable
custom tools and the MCP bridge, `MCP_WORKSPACE_TOKEN` / `MCP_IDENTITY_TOKENS` for Vault
`static_bearer` auth, `LOG_FORMAT=console` for human-readable local logs.

## Live setup

1. **Qoder side**: create a Service Account key (`QODER_SA_KEY`) with Forward access; note the
   Environment id and model for the Template. SATs are exchanged at runtime (admin scope
   `qca.access forward.access`, ≤12 h TTL) and refreshed automatically on 401/expiry.
2. **B3 side**: create an AgentDuet connector bound to your WhatsApp number and TELCO
   subscriber; set `AGENTDUET_API_KEY` + `AGENTDUET_CONNECTOR_UUID`. For staging, override
   `AGENTDUET_BASE_URL`.
3. **Bootstrap the Template** once per environment:

   ```bash
   curl -sX POST localhost:8080/admin/templates/bootstrap \
     -H "Authorization: Bearer $ADMIN_API_TOKEN"
   ```

4. **Verify**: `curl localhost:8080/healthz` → `{"status":"ok"}`,
   `curl localhost:8080/readyz` → `{"status":"ready"}` (503 when the DB is unreachable).

## Admin API (bearer `ADMIN_API_TOKEN`)

| Endpoint | Purpose |
| --- | --- |
| `POST /admin/templates/bootstrap` | ensure the configured Template exists |
| `POST /admin/identities` | ensure an Identity for `{"external_id": "..."}` |
| `POST /admin/files` | multipart upload (§10) under an Identity SAT → `file_id` |
| `POST /admin/identities/{id}/disable` | new executions 409 `identity_disabled`; in-flight ones finish |
| `POST /admin/identities/{id}/enable` | re-allow executions |
| `POST /admin/identities/{id}/clear` | archive Configs/Sessions/Vaults, delete files; Identity remains |
| `DELETE /admin/identities/{id}` | no new sessions; history retained; next message re-creates |
| `POST /admin/identities/{id}/templates/{tid}/config` | Identity Config overrides (omitted = keep, `null` = inherit) |
| `GET /admin/usage/report` | latest hourly reconciliation report (404 before the first run) |
| `GET /admin/usage/stats` | account-level current values from Forward |

Lifecycle calls are **Forward-first**: a remote failure (e.g. 409 `ADMIN_IDENTITY_READ_ONLY`,
clear during a Schedule Run) leaves local state untouched. On success the local store is
synced (enabled flag / archived sessions / soft-delete tombstone) and the cached Identity SAT
is dropped.

Identity Config example — append a system instruction and un-pin the model:

```bash
curl -sX POST localhost:8080/admin/identities/idn_1/templates/tmpl_1/config \
  -H "Authorization: Bearer $ADMIN_API_TOKEN" -H "Content-Type: application/json" \
  -d '{"identity_config": {"system": {"mode": "append", "content": "Be brief."}, "model": null}}'
```

## Usage accounting & reconciliation

- Every `span.model_request_end` event appends its `model_usage.credits` **increment** to
  `usage_ledger` (deduplicated by event ID); `session.usage` events store the **cumulative**
  `usage.total_credits` per session (latest snapshot wins).
- The reconciler ticks at **minute 10** each hour (`Asia/Shanghai`), safely past the API's
  :05 aggregation of the prior hour, and compares `GET /usage/identities` windows
  (`YYYY-MM-DDTHH:00:00`, `[start, end)`) against ledger totals per Identity. Credits are
  kept to 2 decimals; a 1-cent tolerance covers server flooring vs ledger rounding.
- Each hour is a dedup lease (`kind="usage_hour"`): crash-safe, exactly-once per hour, with
  up to `USAGE_RECONCILE_CATCHUP_HOURS` (default 24, max 744) replayed after downtime.
- Mismatches log a warning and bump `b3_usage_reconcile_mismatches_total`; the full report
  (per-identity server/ledger/delta, template usage, session snapshot cross-check) is served
  at `GET /admin/usage/report`.

## Observability

- **Logs**: structlog JSON on stdout (`LOG_FORMAT=console` for local). Every HTTP request
  binds `request_id` (echoed as `X-Request-ID`), turns bind
  `external_id/conversation/message_id/identity_id/session_id`, calls bind
  `call_id/external_id/identity_id`.
- **Metrics** (`GET /metrics`, dedicated Prometheus registry):
  `b3_http_requests_total{method,path,status}` (route-template labels),
  `b3_http_request_duration_seconds`, `b3_turns_total{outcome}`,
  `b3_turn_duration_seconds`, `b3_voice_calls_total{outcome}`,
  `b3_usage_reconcile_runs_total{outcome}`, `b3_usage_reconcile_mismatches_total`.
- **Probes**: `/healthz` = liveness (no dependency checks); `/readyz` = readiness
  (DB `SELECT 1`; 503 drains traffic without a restart). Both are unauthenticated.

## Pilot runbook

1. Deploy (below), bootstrap the Template, confirm `/readyz` is green.
2. **WhatsApp**: send a message from a pilot number; watch a turn complete in the logs
   (`b3_turns_total{outcome="success"}` increments) and the reply arrive. Send a second
   message within 30 min → same Forward session; after the silence window → rollover.
3. **Voice**: call the TELCO subscriber; verify two-way audio, speak over a reply
   (interruption clears playback), hang up (graceful close; `b3_voice_calls_total{outcome="completed"}`).
4. **Tools**: ask "where is my order …" (business API configured) → `lookup_order` executes
   in-turn; ask the agent to message you → `send_whatsapp_message` reaches only your conversation.
5. **MCP** (if mounted): register `https://<host>/mcp` in the Template's `mcp_servers` with a
   Vault `static_bearer` token; verify workspace vs identity permission scoping.
6. **Usage**: after minute 10 of the next hour, `GET /admin/usage/report` shows the window
   with `mismatches: 0`. Force-check account totals with `GET /admin/usage/stats`.
7. **Lifecycle drill**: disable a pilot Identity → new messages fail with 409
   `identity_disabled`; enable → recovery; clear → fresh session on next message; delete →
   next message re-creates a NEW Identity while history stays queryable.
8. **Restart drill**: `SIGTERM` mid-turn → in-flight events finish, leases recover on startup
   (`reset_processing`), missed usage hours replay oldest-first.

Contract tests against live endpoints are opt-in: `RUN_CONTRACT=1 uv run pytest -m contract`
(requires real credentials in env). Chaos lane: `RUN_CHAOS=1` (toxiproxy).

## Deployment

```bash
docker build -f deploy/Dockerfile -t b3-qoder-backend .
docker run -d --name b3-backend -p 8080:8080 \
  --env-file .env -e DATABASE_URL=sqlite+aiosqlite:////data/b3_backend.db \
  -v b3-data:/data b3-qoder-backend
```

The image runs `alembic upgrade head` before starting (idempotent), runs as a non-root user,
and keeps SQLite on the `/data` volume. For production prefer Postgres:
`DATABASE_URL=postgresql+asyncpg://...`. The process handles `SIGINT`/`SIGTERM` itself:
HTTP intake stops first, the AgentDuet link disconnects, in-flight handlers finish, then the
engine is disposed — give the container a generous `stop_grace_period`.

## Verification gates

```bash
uv run pytest -q        # unit lane: no network, no Docker
uv run ruff check .
uv run pyright
```

All three must be green before shipping (current: 166 passed, 2 opt-in skips; 0 lint/type errors).