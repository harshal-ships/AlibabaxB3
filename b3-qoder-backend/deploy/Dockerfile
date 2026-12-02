# syntax=docker/dockerfile:1
# B3Networks <-> Qoder Forward backend (single process: HTTP + AgentDuet + reconciler).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

# Dependency layer first (cached until pyproject/uv.lock change).
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY alembic.ini ./
COPY src ./src
RUN uv sync --frozen --no-dev

RUN useradd --create-home app && mkdir -p /data && chown -R app:app /app /data
USER app

# SQLite lives on a volume by default; point DATABASE_URL at Postgres in prod.
ENV DATABASE_URL=sqlite+aiosqlite:////data/b3_backend.db
VOLUME ["/data"]
EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=4)"

# Schema first, then the app (which owns SIGINT/SIGTERM for graceful drain).
CMD ["sh", "-c", "alembic upgrade head && exec b3-backend"]