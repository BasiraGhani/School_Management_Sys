# syntax=docker/dockerfile:1
# Production image of the backend API (P9-04, docs/DEPLOYMENT.md).
# Build: docker compose build   (from the repository root)

FROM python:3.12.16-slim-trixie AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# --- dependencies and the app, installed into /app/.venv with uv ------------------------------
FROM base AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

# --- runtime ----------------------------------------------------------------------------------
FROM base
# pg_dump/pg_restore for backups (P9-03), matching the postgres:17 server; tzdata for the
# scheduled backup's local time.
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-17 tzdata \
    && rm -rf /var/lib/apt/lists/*
RUN useradd --system --uid 10001 --gid 0 --home-dir /app --no-create-home sayeq \
    && mkdir -p /data/uploads /data/backups \
    && chown -R 10001:0 /data
WORKDIR /app
COPY --from=build /app /app
COPY docker/entrypoint.sh docker/scheduled-backup.sh /usr/local/bin/
ENV PATH=/app/.venv/bin:$PATH \
    ENV=production \
    UPLOAD_DIR=/data/uploads \
    BACKUP_DIR=/data/backups \
    PG_DUMP=/usr/lib/postgresql/17/bin/pg_dump \
    PG_RESTORE=/usr/lib/postgresql/17/bin/pg_restore
USER 10001
EXPOSE 8000
VOLUME ["/data/uploads", "/data/backups"]
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"]
ENTRYPOINT ["entrypoint.sh"]
CMD ["serve"]
