# Setup Guide

<cite>
**Referenced Files in This Document**
- [README.md](file://b3-qoder-backend/README.md)
- [SETUP.md](file://b3-qoder-backend/SETUP.md)
- [pyproject.toml](file://b3-qoder-backend/pyproject.toml)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [__main__.py](file://b3-qoder-backend/src/b3_backend/__main__.py)
- [Dockerfile](file://b3-qoder-backend/deploy/Dockerfile)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Prerequisites](#prerequisites)
4. [Environment Variables](#environment-variables)
5. [Local Installation](#local-installation)
6. [Database Initialization](#database-initialization)
7. [Starting the Service](#starting-the-service)
8. [Bootstrap and Verification](#bootstrap-and-verification)
9. [Pilot Test Checklist](#pilot-test-checklist)
10. [Deployment](#deployment)
11. [Troubleshooting](#troubleshooting)
12. [Operational Notes](#operational-notes)
13. [Conclusion](#conclusion)

## Introduction
This guide walks you through setting up the B3Networks backend that connects AgentDuet (WhatsApp and TELCO voice) to Qoder Cloud Agents in Forward mode. It covers prerequisites, credentials, local setup, database initialization, bootstrap, verification, pilot testing, deployment, and troubleshooting.

The service is a single Python process that owns HTTP intake, AgentDuet connectivity, usage reconciliation, identity lifecycle, custom tools, and an optional MCP bridge.

**Section sources**
- [README.md:1-23](file://b3-qoder-backend/README.md#L1-L23)
- [SETUP.md:1-5](file://b3-qoder-backend/SETUP.md#L1-L5)

## Project Structure
At a high level, the repository contains:
- Backend source under `src/b3_backend/`
- Tests under `tests/`
- Deployment configuration under `deploy/`
- Package metadata and tooling under `pyproject.toml`
- End-to-end setup instructions under `SETUP.md`
- Architecture and admin API documentation under `README.md`

```mermaid
graph TB
A["Repository Root"] --> B["b3-qoder-backend"]
B --> C["src/b3_backend/"]
B --> D["tests/"]
B --> E["deploy/Dockerfile"]
B --> F["pyproject.toml"]
B --> G["README.md"]
B --> H["SETUP.md"]
C --> I["app.py<br/>Composition root"]
C --> J["config.py<br/>Settings"]
C --> K["__main__.py<br/>Console entrypoint"]
```

**Diagram sources**
- [README.md:24-43](file://b3-qoder-backend/README.md#L24-L43)
- [pyproject.toml:1-26](file://b3-qoder-backend/pyproject.toml#L1-L26)

**Section sources**
- [README.md:24-43](file://b3-qoder-backend/README.md#L24-L43)
- [pyproject.toml:1-26](file://b3-qoder-backend/pyproject.toml#L1-L26)

## Prerequisites
Before starting, ensure you have:
- Python 3.12
- `uv` for dependency management
- A Qoder enterprise organization account with access to Service Accounts
- A B3 AgentDuet connector bound to a WhatsApp number and a TELCO voice number

Install `uv` using the official installer if needed.

**Section sources**
- [SETUP.md:8-16](file://b3-qoder-backend/SETUP.md#L8-L16)
- [pyproject.toml:1-5](file://b3-qoder-backend/pyproject.toml#L1-L5)

## Environment Variables
You will configure settings via environment variables or a `.env` file. The application reads them through pydantic-settings.

### Required Variables
| Variable | Purpose | Notes |
| --- | --- | --- |
| `AGENTDUET_API_KEY` | B3Networks AgentDuet API key | From the AgentDuet dashboard |
| `AGENTDUET_CONNECTOR_UUID` | Connector handling WhatsApp + TELCO traffic | Must be non-empty |
| `QODER_SA_KEY` | Qoder Service Account key exchanged for SATs at runtime | Enterprise-only; never stored long-term |
| `ADMIN_API_TOKEN` | Bearer token protecting `/admin/*` endpoints | Minimum 16 characters |
| `QODER_ENVIRONMENT_ID` | Qoder Forward environment id used during template bootstrap | Retrieved from Qoder API |
| `QODER_MODEL` | Model id selected from your Qoder account’s model catalog | Catalog is account-specific |

### Optional but Commonly Used Variables
| Variable | Purpose | Notes |
| --- | --- | --- |
| `DATABASE_URL` | Database connection string | Default is SQLite; production should use Postgres |
| `B3_BUSINESS_API_BASE_URL` | Base URL for internal business API | Enables custom tools and MCP bridge |
| `B3_BUSINESS_API_TOKEN` | Token for business API calls | Required when business API base URL is set |
| `MCP_WORKSPACE_TOKEN` | Vault static bearer token for MCP workspace | Used by MCP bridge |
| `MCP_IDENTITY_TOKENS` | Mapping of Vault tokens to identities | Used by MCP bridge |
| `LOG_FORMAT` | Log format | Use `console` locally, `json` in production |
| `ENVIRONMENT` | Runtime environment | Values include `local`, `staging`, `prod` |

Important notes:
- `QODER_PAT` can be used only in `local` mode for development/testing. It cannot be used in staging or production.
- When both `QODER_SA_KEY` and `QODER_PAT` are present, the SA Key takes precedence.
- The Admin API token must be at least 16 characters.

**Section sources**
- [README.md:57-70](file://b3-qoder-backend/README.md#L57-L70)
- [SETUP.md:17-55](file://b3-qoder-backend/SETUP.md#L17-L55)
- [config.py:8-59](file://b3-qoder-backend/src/b3_backend/config.py#L8-L59)
- [config.py:61-117](file://b3-qoder-backend/src/b3_backend/config.py#L61-L117)

## Local Installation
Follow these steps to install dependencies and prepare your environment:

1. Navigate into the backend directory.
2. Sync dependencies using `uv`.
3. Copy the example environment file and edit it with your values.

```bash
cd b3-qoder-backend
uv sync
cp .env.example .env
```

Edit `.env` with at least the required variables listed above. For local development, also set `LOG_FORMAT=console` for readable logs.

**Section sources**
- [README.md:49-55](file://b3-qoder-backend/README.md#L49-L55)
- [SETUP.md:56-77](file://b3-qoder-backend/SETUP.md#L56-L77)

## Database Initialization
The application uses Alembic for schema migrations. By default, it uses SQLite unless you provide a Postgres connection string.

Run the migration command before starting the service:

```bash
uv run alembic upgrade head
```

If you are deploying with Docker, the image runs migrations automatically before starting the app.

**Section sources**
- [README.md:53-54](file://b3-qoder-backend/README.md#L53-L54)
- [SETUP.md:79-88](file://b3-qoder-backend/SETUP.md#L79-L88)
- [Dockerfile:24-33](file://b3-qoder-backend/deploy/Dockerfile#L24-L33)

## Starting the Service
Start the backend using the console entrypoint:

```bash
uv run b3-backend
```

Alternatively, you can run the module directly:

```bash
uv run python -m b3_backend
```

Startup order:
1. Configure logging based on settings.
2. Build the database engine and session factory.
3. Recover any stale processing leases.
4. Exchange tokens if a Qoder SA Key is configured.
5. Connect to AgentDuet.
6. Start the HTTP server on the configured host and port.
7. Start the usage reconciler (ticks at minute 10 in Asia/Shanghai).

The process handles graceful shutdown on `SIGINT` or `SIGTERM`: HTTP intake stops first, AgentDuet disconnects, in-flight handlers finish, and the database engine is disposed.

**Section sources**
- [README.md:170-183](file://b3-qoder-backend/README.md#L170-L183)
- [SETUP.md:86-88](file://b3-qoder-backend/SETUP.md#L86-L88)
- [app.py:96-226](file://b3-qoder-backend/src/b3_backend/app.py#L96-L226)
- [__main__.py:1-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L1-L16)

## Bootstrap and Verification
After starting the service, perform one-time template bootstrap and verify health endpoints.

### Bootstrap Template
Use the Admin API token to create the Forward template from your environment and model:

```bash
curl -sX POST localhost:8080/admin/templates/bootstrap \
  -H "Authorization: Bearer $ADMIN_API_TOKEN"
```

Expected response includes a template id.

### Health and Readiness Checks
- Liveness: returns status ok when the process is running.
- Readiness: returns ready when dependencies such as the database are reachable; returns 503 otherwise.
- Metrics: exposes Prometheus metrics.

```bash
curl localhost:8080/healthz
curl localhost:8080/readyz
curl localhost:8080/metrics
```

**Section sources**
- [README.md:72-89](file://b3-qoder-backend/README.md#L72-L89)
- [SETUP.md:90-103](file://b3-qoder-backend/SETUP.md#L90-L103)
- [app.py:68-86](file://b3-qoder-backend/src/b3_backend/app.py#L68-L86)

## Pilot Test Checklist
Use this checklist to validate end-to-end functionality:

| # | Test | Pass Criteria |
| --- | --- | --- |
| 1 | Service up | `/healthz` and `/readyz` return ok/ready; bootstrap returned a template id |
| 2 | WhatsApp | Send a message to the pilot number; receive an AI reply; subsequent messages within the session window continue the same session |
| 3 | Voice | Call the TELCO number; verify two-way audio; interruption clears playback; hang up completes cleanly |
| 4 | Tools | Ask about an order; the correct order is returned for that caller |
| 5 | Usage | After minute 10 of the next hour, the usage report shows no mismatches |
| 6 | Restart | Graceful restart does not lose or duplicate messages |

Optional hardening later includes identity lifecycle drills, MCP bridge validation, and chaos testing.

**Section sources**
- [SETUP.md:105-122](file://b3-qoder-backend/SETUP.md#L105-L122)
- [README.md:147-168](file://b3-qoder-backend/README.md#L147-L168)

## Deployment
Build and run the containerized service:

```bash
docker build -f deploy/Dockerfile -t b3-qoder-backend .
docker run -d --name b3-backend -p 8080:8080 \
  --env-file .env -v b3-data:/data b3-qoder-backend
```

Production recommendations:
- Use Postgres instead of SQLite.
- Set `LOG_FORMAT=json`.
- Provide secrets through a secrets manager.
- Ensure `stop_grace_period` is generous because the process drains in-flight work.
- Allow outbound HTTPS/WSS to Qoder and AgentDuet endpoints.
- Keep `/admin/*` and `/metrics` internal-only.
- Configure proxy idle timeouts for SSE connections to at least five minutes.

The Docker image:
- Installs dependencies without dev packages.
- Runs migrations before starting the app.
- Runs as a non-root user.
- Persists SQLite data on `/data`.
- Exposes port 8080.
- Includes a healthcheck against `/healthz`.

**Section sources**
- [README.md:170-183](file://b3-qoder-backend/README.md#L170-L183)
- [SETUP.md:134-148](file://b3-qoder-backend/SETUP.md#L134-L148)
- [Dockerfile:1-33](file://b3-qoder-backend/deploy/Dockerfile#L1-L33)

## Troubleshooting
Common issues and resolutions:

| Symptom | Cause / Fix |
| --- | --- |
| Startup validation error | Missing required environment variable or `ADMIN_API_TOKEN` shorter than 16 characters |
| Admin SAT exchange failed with 401 | Bad or revoked SA Key; verify `QODER_SA_KEY`; PATs are only used in local mode |
| Bootstrap returns 400 | `QODER_ENVIRONMENT_ID` or `QODER_MODEL` missing or invalid for your account |
| `/readyz` returns 503 | Database unreachable; check `DATABASE_URL` and volume mounts |
| No reply to WhatsApp | Wrong connector UUID or template bootstrap not executed; review logs in console format |
| Voice call fails quickly | Claim window is short; check process load and ensure WSS outbound is allowed |
| Usage report returns 404 | Normal until the first hourly run at minute 10 in Asia/Shanghai |
| Usage mismatches | Confirm the hour is complete; a small rounding tolerance is built in |

Additional operational guidance:
- Use `LOG_FORMAT=console` locally for human-readable logs.
- Monitor metrics such as turns total, voice calls total, and usage reconcile mismatches.
- Contract tests require real credentials and are opt-in.
- Chaos tests require network fault injection and are opt-in.

**Section sources**
- [SETUP.md:150-161](file://b3-qoder-backend/SETUP.md#L150-L161)
- [README.md:133-168](file://b3-qoder-backend/README.md#L133-L168)

## Operational Notes
Key operational behaviors to keep in mind:

- **Authentication flow**: The service exchanges a Qoder SA Key for short-lived tokens at runtime. Tokens are refreshed automatically on authentication errors or expiry.
- **Identity isolation**: Per-customer Identity tokens are central to the isolation model. In local mode with a PAT, per-Identity SAT isolation is disabled.
- **Usage accounting**: Every relevant event increments usage counters; an hourly reconciler compares ledger totals against the Forward usage API.
- **Graceful shutdown**: The process stops HTTP intake first, disconnects external links, lets in-flight handlers finish, and then disposes resources.
- **Observability**: Structured JSON logs, Prometheus metrics, and liveness/readiness probes are available out of the box.

```mermaid
flowchart TD
Start(["Service Start"]) --> LoadSettings["Load Settings from Environment"]
LoadSettings --> InitDB["Initialize Database Engine and Sessions"]
InitDB --> RecoverLeases["Recover Stale Processing Leases"]
RecoverLeases --> AuthFlow{"SA Key Available?"}
AuthFlow --> |Yes| ExchangeTokens["Exchange SA Key for Short-Lived Tokens"]
AuthFlow --> |No| SkipAuth["Skip SA Key Exchange"]
ExchangeTokens --> ConnectAgentDuet["Connect to AgentDuet"]
SkipAuth --> ConnectAgentDuet
ConnectAgentDuet --> StartHTTP["Start HTTP Server"]
StartHTTP --> StartReconciler["Start Usage Reconciler"]
StartReconciler --> Running(["Running"])
Running --> ShutdownSignal{"Shutdown Signal?"}
ShutdownSignal --> |No| Running
ShutdownSignal --> |Yes| StopHTTP["Stop HTTP Intake"]
StopHTTP --> DisconnectAgentDuet["Disconnect AgentDuet"]
DisconnectAgentDuet --> FinishHandlers["Finish In-Flight Handlers"]
FinishHandlers --> DisposeResources["Dispose Resources"]
DisposeResources --> End(["Exit"])
```

**Diagram sources**
- [app.py:96-226](file://b3-qoder-backend/src/b3_backend/app.py#L96-L226)
- [config.py:8-59](file://b3-qoder-backend/src/b3_backend/config.py#L8-L59)

**Section sources**
- [README.md:118-168](file://b3-qoder-backend/README.md#L118-L168)
- [SETUP.md:28-51](file://b3-qoder-backend/SETUP.md#L28-L51)
- [app.py:96-226](file://b3-qoder-backend/src/b3_backend/app.py#L96-L226)

## Conclusion
You now have everything needed to install, configure, bootstrap, verify, test, and deploy the B3Networks backend. Follow the prerequisite checks, fill in the required environment variables, initialize the database, bootstrap the template, and run the pilot checklist. For production, prefer Postgres, structured logs, proper secret management, and careful network and proxy configuration. If issues arise, use the troubleshooting table and observability endpoints to diagnose problems quickly.

[No sources needed since this section summarizes without analyzing specific files]