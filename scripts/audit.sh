#!/usr/bin/env bash
# Dependency audit (P9-02): fail when a locked dependency has a known vulnerability.
#
#   backend:  pip-audit over every package in backend/uv.lock (runtime and development), using
#             the PyPI advisory database. pip-audit does not grade severity, so any known
#             vulnerability fails the audit (this includes every high-severity one).
#   frontend: npm audit over frontend/package-lock.json, failing on high or critical.
#
#   scripts/audit.sh            both
#   scripts/audit.sh backend    or frontend
#
# Needs network access (advisory databases). Run by the `audit` job in .github/workflows/ci.yml
# and by `scripts/ci.sh audit`.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:-all}"
PIP_AUDIT_VERSION="2.10.1"

backend() {
  cd "$ROOT/backend"
  local requirements
  requirements="$(mktemp)"
  trap 'rm -f "$requirements"' RETURN
  # The exported requirements carry hashes, so pip-audit checks exactly the locked versions
  # without installing anything.
  uv export --locked --format requirements-txt --no-emit-project --quiet -o "$requirements"
  uvx "pip-audit@$PIP_AUDIT_VERSION" -r "$requirements" --disable-pip --progress-spinner off
}

frontend() {
  cd "$ROOT/frontend"
  npm audit --audit-level=high
}

case "$TARGET" in
  all) backend; frontend ;;
  backend) backend ;;
  frontend) frontend ;;
  *) echo "usage: scripts/audit.sh [all|backend|frontend]" >&2; exit 2 ;;
esac
