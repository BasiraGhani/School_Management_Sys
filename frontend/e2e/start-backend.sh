#!/usr/bin/env bash
# The real backend for the end-to-end tests (P9-05): a new SQLite database in e2e/.data, migrated,
# with the first admin and the reference data from the CLI, served on E2E_API_PORT. The tests
# seed the rest through the API (e2e/global-setup.ts).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="$HERE/.data"
rm -rf "$DATA"
mkdir -p "$DATA"

export ENV=development
export DATABASE_URL="sqlite:///$DATA/e2e.db"
export UPLOAD_DIR="$DATA/uploads"
export BACKUP_DIR="$DATA/backups"
export SECRET_KEY="e2e-only-secret-key-not-used-anywhere-else"
export TIMEZONE="Asia/Kabul"
# Every test signs in through the same address.
export LOGIN_ATTEMPTS_PER_IP=100000 LOGIN_ATTEMPTS_PER_USERNAME=100000 REFRESH_ATTEMPTS_PER_IP=100000

cd "$HERE/../../backend"
uv run alembic upgrade head
ADMIN_PASSWORD="${E2E_ADMIN_PASSWORD:?}" uv run python -m app.cli create-admin \
  --username admin --full-name "E2E Admin"
uv run python -m app.cli seed-reference
exec uv run uvicorn app.main:app --host 127.0.0.1 --port "${E2E_API_PORT:?}"
