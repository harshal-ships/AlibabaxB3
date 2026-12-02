# SETUP — b3-qoder-backend

End-to-end setup guide: credentials → local run → first tests → deployment.
Companion docs: `README.md` (architecture & admin API), `docs/IT-REQUEST.md` (what to ask IT), `.env.example` (all variables).

---

## 1. Prerequisites

- **Python 3.12** + **uv**
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```
- A **Qoder enterprise organization** account (SA Keys are enterprise-only)
- A **B3 AgentDuet** connector bound to a WhatsApp number and a TELCO voice number

## 2. Credentials — where to get each value

| Variable | Source | Notes |
| --- | --- | --- |
| `QODER_SA_KEY` | Qoder console → org admin → **Service Accounts** → create account (bind to workspace) → **Create API Key** | Shown **once**. Enterprise org required. [Docs](https://docs.qoder.com/cloud-agents/api/conventions/authentication) |
| `QODER_ENVIRONMENT_ID` | `GET https://api.qoder.com/api/v1/forward/environments` (Bearer PAT or SAT) | Copy the `env_…` id; create one if the list is empty. Forward Templates reference Forward environments. [Docs](https://docs.qoder.com/cloud-agents/api/forward/environments/list) |
| `QODER_MODEL` | `GET https://api.qoder.com/api/v1/forward/models` (Bearer PAT or admin SAT) | Use a returned `id` — the catalog is **account-specific** (e.g. `auto`, `fast`, `qmodel_latest`; `ultimate` may not exist for your org). [Docs](https://docs.qoder.com/cloud-agents/api/forward/models/list) |
| `AGENTDUET_API_KEY` | B3 AgentDuet dashboard | For the connector handling WA + TELCO |
| `AGENTDUET_CONNECTOR_UUID` | B3 AgentDuet dashboard | The connector bound to your pilot numbers |
| `ADMIN_API_TOKEN` | **Generate yourself**: `openssl rand -hex 32` | Protects this backend's own `/admin/*` API; ≥16 chars enforced |

**PAT vs SA Key:** a Personal Access Token (console → Settings → Personal Access Tokens,
starts with `pt-`) **cannot run this backend in staging/prod** — both token-issuance
endpoints (`/serviceToken/exchange` and `/identities/{id}/service_account_tokens`) accept
**only the SA Key**, and per-customer Identity SATs are the core of the isolation model.

Per the architecture spec (§03), **development and testing can use a PAT**. The backend
supports this natively as a **local-only** mode: set `QODER_PAT=pt-...` in `.env` with
`ENVIRONMENT=local` and leave `QODER_SA_KEY` empty. The PAT is then used directly as the
bearer for the Forward APIs, with a startup warning that per-Identity SAT isolation is
disabled (all callers share one credential) and `revoke()` is rejected. The SA Key always
takes precedence when set; startup **fails** if `QODER_PAT` is set in `staging`/`prod`.

While waiting for the SA Key you can also verify credentials directly against the Forward API:

```bash
export QODER_PAT="pt-..."
curl -s https://api.qoder.com/api/v1/forward/models       -H "Authorization: Bearer $QODER_PAT"
curl -s https://api.qoder.com/api/v1/forward/environments -H "Authorization: Bearer $QODER_PAT"
```

With a PAT you can also create Templates/Sessions manually and exercise SSE streaming,
custom-tool callbacks, and inspect exact `session.usage` / `agent.message` payload shapes
(useful for confirming the flagged assumptions in `usage/recorder.py`) — without touching
the SA-Key-only production auth.

Optional (custom tools / MCP bridge): `B3_BUSINESS_API_BASE_URL` + `B3_BUSINESS_API_TOKEN`
(internal business API), `MCP_WORKSPACE_TOKEN` / `MCP_IDENTITY_TOKENS` (Vault bearer tokens).

## 3. Install & configure

```bash
cd b3-qoder-backend
uv sync                       # .venv from uv.lock (Python 3.12)
cp .env.example .env
```

Edit `.env` — minimum for a working pilot:

```dotenv
AGENTDUET_API_KEY=<from dashboard>
AGENTDUET_CONNECTOR_UUID=<connector uuid>
QODER_SA_KEY=<service account key>
QODER_ENVIRONMENT_ID=env_...
QODER_MODEL=qmodel_latest     # pick from YOUR account's /forward/models list
ADMIN_API_TOKEN=<output of openssl rand -hex 32>
LOG_FORMAT=console            # readable logs locally; json in production
```

Everything else has sane defaults (SQLite DB, port 8080, 30-min session window,
hourly usage reconciliation on).

## 4. Database & run

```bash
uv run alembic upgrade head   # create schema (SQLite file ./b3_backend.db)
uv run b3-backend             # or: uv run python -m b3_backend
```

Startup order is automatic: SAT exchange → AgentDuet connect → HTTP on :8080 →
usage reconciler (ticks at minute 10, Asia/Shanghai). Stop with Ctrl-C / SIGTERM
(drains in-flight work gracefully).

## 5. Bootstrap & verify

```bash
export ADMIN_API_TOKEN=<your token>

# one-time: create the Forward Template from QODER_ENVIRONMENT_ID + QODER_MODEL
curl -sX POST localhost:8080/admin/templates/bootstrap \
  -H "Authorization: Bearer $ADMIN_API_TOKEN"
# → {"template_id":"tmpl_..."}

curl localhost:8080/healthz   # {"status":"ok"}     liveness
curl localhost:8080/readyz    # {"status":"ready"}  DB reachable
curl localhost:8080/metrics   # Prometheus text
```

## 6. Pilot test checklist (6 checks)

| # | Test | Pass = |
| --- | --- | --- |
| 1 | Service up | healthz/readyz ok, bootstrap returned `tmpl_…` |
| 2 | WhatsApp | message the pilot number → AI reply; 2nd message within 30 min continues the same session |
| 3 | Voice | call the TELCO number → two-way audio; speak over the reply (playback stops); hang up cleanly |
| 4 | Tools* | "where is my order X" → correct order, only for that caller |
| 5 | Usage | after minute 10 of the next hour: `GET /admin/usage/report` → `mismatches: 0` |
| 6 | Restart | SIGTERM mid-conversation → no lost or duplicated messages |

\* requires `B3_BUSINESS_API_BASE_URL` configured.

Useful metrics while testing: `b3_turns_total{outcome="success"}`,
`b3_voice_calls_total{outcome="completed"}`, `b3_usage_reconcile_mismatches_total`.

Optional hardening later: identity lifecycle drill
(disable → 409 on new turns → enable → clear → delete), MCP bridge, chaos lane.

## 7. Verification gates (dev)

```bash
uv run pytest -q              # unit lane: no network needed (166 tests)
uv run ruff check .
uv run pyright
# opt-in live lanes (real credentials in env):
RUN_CONTRACT=1 uv run pytest -m contract
```

## 8. Deployment (after local pilot)

```bash
docker build -f deploy/Dockerfile -t b3-qoder-backend .
docker run -d --name b3-backend -p 8080:8080 \
  --env-file .env -v b3-data:/data b3-qoder-backend
```

- Image runs migrations before start, non-root, SQLite on `/data` volume.
- **Production**: use Postgres (`DATABASE_URL=postgresql+asyncpg://user:pass@host/db`),
  `LOG_FORMAT=json`, secrets from a secrets manager, `stop_grace_period ≥ 60s`.
- Network: outbound HTTPS/WSS to `api.qoder.com` + `openapi.qoder.sh` + AgentDuet;
  keep `/admin/*` and `/metrics` internal-only; SSE connections need proxy idle
  timeouts ≥ 5 min.
- Full IT requirements: `docs/IT-REQUEST.md`.

## 9. Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| Startup validation error | Missing required env var or `ADMIN_API_TOKEN` < 16 chars — check `.env` |
| `admin SAT exchange failed: HTTP 401` | Bad/revoked SA Key — check `QODER_SA_KEY` (PATs are only used when it is unset, in local mode) |
| Bootstrap returns 400 | `QODER_ENVIRONMENT_ID` / `QODER_MODEL` not set or not valid for your account |
| `GET /readyz` → 503 | DB unreachable — check `DATABASE_URL` / volume |
| No reply to WhatsApp | Connector UUID wrong, or template bootstrap not run; check logs (console format) |
| Voice call fails fast | Claim window is 10 s — check process load; realtime needs WSS outbound allowed |
| Usage report 404 | Normal until the first hourly run (minute 10, Asia/Shanghai) |
| Usage mismatches | Confirm the hour is complete; 1-cent rounding tolerance is built in |