---
kind: build_system
name: Hatchling-based Python build with uv, pytest, ruff & pyright tooling
category: build_system
scope:
    - '**'
source_files:
    - b3-qoder-backend/pyproject.toml
    - b3-qoder-backend/uv.lock
    - b3-qoder-backend/alembic.ini
    - b3-qoder-backend/src/b3_backend/migrations/env.py
    - b3-qoder-backend/src/b3_backend/migrations/script.py.mako
---

## Build System Overview

The repository is a Python backend built with **PEP 517/621** using **hatchling** as the build backend. There are no Makefiles, Dockerfiles, CI pipelines, or shell scripts in the repository — the build and toolchain are defined entirely through `pyproject.toml`.

### Toolchain

- **Dependency manager**: `uv` (evidenced by the presence of `uv.lock`, `.venv/`, and `.ruff_cache/` under `b3-qoder-backend/`).
- **Build backend**: `hatchling.build` (`[build-system]` in `pyproject.toml`).
- **Python version**: pinned to `>=3.12,<3.13` via `[project] requires-python`; ruff target and pyright both target `py312`.
- **Package name / entry point**: `b3-qoder-backend==0.1.0`, console script `b3-backend = "b3_backend.__main__:main"`.
- **Distribution layout**: wheel packages sourced from `src/b3_backend` (`[tool.hatch.build.targets.wheel] packages = ["src/b3_backend"]`).

### Dependency Management

Runtime dependencies are declared in `[project].dependencies` (agentduet, httpx, websockets, mcp, fastapi, uvicorn, sqlalchemy, asyncpg, aiosqlite, alembic, pydantic-settings, structlog, prometheus-client, soxr). Development-only dependencies live in `[dependency-groups] dev` (pytest, pytest-asyncio, respx, ruff, pyright) — this is a `uv` feature; there is no `requirements.txt`.

### Linting & Type Checking

- **Ruff**: configured via `[tool.ruff]` with `line-length = 100`, `target-version = "py312"`. The `.ruff_cache/` directory confirms it runs locally.
- **Pyright**: configured via `[tool.pyright]` with `pythonVersion = "3.12"`, `typeCheckingMode = "standard"`, pointing at `venvPath = "."` and `venv = ".venv"`.

### Testing

- **Framework**: pytest with `pytest-asyncio`.
- **Configuration**: `[tool.pytest.ini_options]` sets `asyncio_mode = "auto"`, `asyncio_default_fixture_loop_scope = "function"`, and `testpaths = ["tests"]`.
- **Markers**:
  - `contract`: tests that hit real AgentDuet/Qoder endpoints, gated behind `RUN_CONTRACT=1`.
  - `chaos`: network fault injection via toxiproxy, gated behind `RUN_CHAOS=1`.
- Tests live under `b3-qoder-backend/tests/` split into `unit/` and `contract/`.

### Database Migrations

Alembic is used for schema migrations: `alembic.ini` plus `src/b3_backend/migrations/` with a single initial migration `versions/0001_initial.py` and a custom env script `migrations/env.py`.

### What Is NOT Present

- No `Makefile`, `Dockerfile`, `docker-compose.yml`, `Jenkinsfile`, `.github/`, `.gitlab-ci.yml`, `tox.ini`, `setup.py`, or `build*.sh` were found anywhere in the repository.
- No CI pipeline or containerization configuration exists in the repo itself.
- No cross-compilation or release automation is present.

### Observed Conventions

- Source code lives under `src/b3_backend/` (src-layout), not flat at the package root.
- Dependencies are locked via `uv.lock` rather than a `requirements.txt`.
- Test categories are opt-in via environment variables (`RUN_CONTRACT=1`, `RUN_CHAOS=1`) rather than separate test runners.