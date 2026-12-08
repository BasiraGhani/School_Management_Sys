#!/usr/bin/env bash
# Run the same checks as .github/workflows/ci.yml, locally.
#
#   scripts/ci.sh             backend and frontend
#   scripts/ci.sh backend     backend only
#   scripts/ci.sh frontend    frontend only (includes the API-types check, which needs uv)
#   scripts/ci.sh audit       dependency audit only (scripts/audit.sh; needs network access)
#   scripts/ci.sh e2e         end-to-end flows only (Playwright; `npx playwright install chromium` once)
#   scripts/ci.sh deploy      production stack smoke test only (scripts/deploy-smoke.sh; Docker)
#
# Note: `npm ci` reinstalls frontend/node_modules from package-lock.json, like CI does.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:-all}"

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

backend() {
  cd "$ROOT/backend"
  step "backend: uv sync --locked";             uv sync --locked
  step "backend: ruff check";                   uv run ruff check .
  step "backend: ruff format --check";          uv run ruff format --check .
  step "backend: mypy app";                     uv run mypy app
  step "backend: pytest with coverage";         uv run pytest --cov=app --cov-report=term-missing
}

frontend() {
  cd "$ROOT/frontend"
  step "frontend: npm ci";                      npm ci
  step "frontend: lint";                        npm run lint
  step "frontend: typecheck";                   npm run typecheck
  step "frontend: test";                        npm run test
  step "frontend: build";                       npm run build
  step "frontend: check:rtl";                   npm run check:rtl
  step "frontend: check:i18n";                  npm run check:i18n
  step "frontend: API types match the backend"
  npm run gen:api
  if [ -n "$(git status --porcelain -- src/types/api.d.ts)" ]; then
    echo "API types are out of date. Run 'npm run gen:api' in frontend/ and commit the result." >&2
    git --no-pager diff -- src/types/api.d.ts
    exit 1
  fi
}

case "$TARGET" in
  all) backend; frontend ;;
  backend) backend ;;
  frontend) frontend ;;
  audit) step "dependency audit"; "$ROOT/scripts/audit.sh" ;;
  e2e) step "end-to-end flows"; (cd "$ROOT/frontend" && npm run e2e) ;;
  deploy) step "deployment smoke test"; "$ROOT/scripts/deploy-smoke.sh" ;;
  *) echo "usage: scripts/ci.sh [all|backend|frontend|audit|e2e|deploy]" >&2; exit 2 ;;
esac

step "all checks passed"
