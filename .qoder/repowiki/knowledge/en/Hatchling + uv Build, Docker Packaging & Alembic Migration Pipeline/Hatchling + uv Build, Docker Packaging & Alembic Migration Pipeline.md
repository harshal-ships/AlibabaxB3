---
kind: build_system
name: Hatchling + uv Build, Docker Packaging & Alembic Migration Pipeline
category: build_system
scope:
    - '**'
source_files:
    - b3-qoder-backend/pyproject.toml
    - b3-qoder-backend/uv.lock
    - b3-qoder-backend/deploy/Dockerfile
    - b3-qoder-backend/alembic.ini
    - b3-qoder-backend/src/b3_backend/migrations/env.py
    - b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py
    - b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py
    - b3-qoder-backend/.env.example
    - b3-qoder-backend/README.md
---

## Build System Overview

The project is a Python FastAPI service built with **Hatchling** as the PEP 517 backend and **uv** as the dependency manager / runner. There are no Makefiles or shell build scripts — all local development, testing, linting, type-checking, packaging, and containerization flow through `pyproject.toml` plus a single `deploy/Dockerfile`.

## Key Files

- `b3-qoder-backend/pyproject.toml` — project metadata, dependencies, dev tool configuration (pytest, ruff, pyright), hatchling wheel target, entry point.
- `b3-qoder-backend/uv.lock` — pinned lockfile consumed by `uv sync --frozen` in CI-like contexts.
- `b3-qoder-backend/deploy/Dockerfile` — production image definition.
- `b3-qoder-backend/alembic.ini` + `src/b3_backend/migrations/` — database migration config and versioned migrations (`0001_initial.py`, `0002_identity_lifecycle.py`).
- `b3-qoder-backend/.env.example` — required environment variables for runtime.
- `b3-qoder-backend/README.md` — documents the canonical developer workflow and verification gates.

## Toolchain & Conventions

### Dependency management
- `requires-python = ">=3.12,<3.13"` pins the supported interpreter range to Python 3.12.
- Runtime deps are declared in `[project]`; dev-only deps live under `[dependency-groups].dev` (`pytest>=8`, `pytest-asyncio>=0.24`, `respx>=0.21`, `ruff>=0.6`, `pyright>=1.1`).
- `uv sync` creates `.venv` from `uv.lock`; `uv run` invokes commands inside that environment. The README's quickstart and deployment sections both use `uv run` as the canonical command prefix.

### Packaging
- `build-system.requires = ["hatchling"]` with `build-backend = "hatchling.build"`.
- Wheel package root is configured via `[tool.hatch.build.targets.wheel] packages = ["src/b3_backend"]` (src-layout).
- Console entry point: `b3-backend = "b3_backend.__main__:main"` under `[project.scripts]`.

### Testing
- pytest is configured in `[tool.pytest.ini_options]`: `asyncio_mode = "auto"`, `asyncio_default_fixture_loop_scope = "function"`, `testpaths = ["tests"]`.
- Two opt-in markers exist:
  - `contract` — hits real AgentDuet/Qoder endpoints; enabled by `RUN_CONTRACT=1`.
  - `chaos` — network fault injection via toxiproxy; enabled by `RUN_CHAOS=1`.
- Unit tests live under `tests/unit/` and are described in the README as "no network, no Docker (respx + local WS servers)".
- Contract tests live under `tests/contract/`.

### Linting & Type Checking
- Ruff: `line-length = 100`, `target-version = "py312"`.
- Pyright: `pythonVersion = "3.12"`, `typeCheckingMode = "standard"`, venv path set to `.venv`.

### Database Migrations
- Alembic script location: `src/b3_backend/migrations`.
- Fallback URL in `alembic.ini`: `sqlite+aiosqlite:///./b3_backend.db`; production uses `DATABASE_URL` (Postgres recommended).
- Migration files are versioned numerically (`0001_initial.py`, `0002_identity_lifecycle.py`) under `src/b3_backend/migrations/versions/`.
- Schema upgrade is invoked before the app starts (see Dockerfile CMD).

### Container Image
- Base: `python:3.12-slim`.
- Uses multi-stage copy of `ghcr.io/astral-sh/uv:latest` to install `/uv` into the image.
- Two-layer `uv sync` strategy: first installs runtime deps only (`--no-dev --no-install-project`), then copies source and installs the project itself — this keeps the dependency layer cached until `pyproject.toml`/`uv.lock` change.
- Runs as non-root user `app` with `/data` volume for SQLite data.
- Exposes port `8080`.
- Healthcheck probes `http://127.0.0.1:8080/healthz`.
- Entrypoint runs `alembic upgrade head && exec b3-backend` so schema migrations execute before the FastAPI process.

### Local Development Workflow (from README)
```
uv sync                          # create .venv from uv.lock
uv run alembic upgrade head      # create schema
uv run b3-backend                # start server
```

### Verification Gates (pre-commit-style checks documented in README)
```
uv run pytest -q        # unit lane
uv run ruff check .     # lint
uv run pyright          # type check
```
The README states "All three must be green before shipping" — this is the repository's stated gate policy.

## Constraints Enforced by Configuration

- Python version is constrained to `>=3.12,<3.13` at the project level (`pyproject.toml [project] requires-python`).
- Dependencies are frozen in CI-like builds via `uv sync --frozen` in the Dockerfile.
- Dev dependencies are excluded from the production image via `--no-dev` flags in both Dockerfile layers.
- The container runs as a non-root user (`USER app`) and exposes only port `8080`.
- The healthcheck enforces that `/healthz` responds within 4s on every 30s interval.
- Alembic migrations run automatically on container start (`alembic upgrade head`), making schema evolution part of the deployment contract.