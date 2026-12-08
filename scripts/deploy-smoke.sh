#!/usr/bin/env bash
# Smoke test of the production stack (P9-04): a clean install from docker-compose.yml.
#
#   scripts/deploy-smoke.sh            build the images, start a throwaway stack, check it,
#                                      remove it again (containers and volumes)
#   scripts/deploy-smoke.sh --no-build use images already built (sayeq-*:$SAYEQ_VERSION)
#
# Checks, as a new school would meet them: the login page over HTTPS with the security
# headers; an app route (/students/1) served by the SPA; the first admin created with the CLI;
# signing in (Secure refresh cookie); the database and API having no route to the internet;
# a backup taken from the API (pg_dump inside the image). Needs docker compose, curl and
# python3. Uses its own project name, ports 18080/18443 and a temporary .env.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT="sayeq-smoke"
HTTP_PORT="${SMOKE_HTTP_PORT:-18080}"
HTTPS_PORT="${SMOKE_HTTPS_PORT:-18443}"
BASE="https://localhost:${HTTPS_PORT}"
BUILD=1
[ "${1:-}" = "--no-build" ] && BUILD=0

WORK="$(mktemp -d)"
ENV_FILE="$WORK/.env"
random() { python3 -c "import secrets; print(secrets.token_hex($1))"; }
ADMIN_PASSWORD="$(random 12)"
cat > "$ENV_FILE" <<EOF
SAYEQ_VERSION=${SAYEQ_VERSION:-smoke}
SITE_ADDRESS=localhost
TLS_MODE=internal
SECRET_KEY=$(random 32)
POSTGRES_PASSWORD=$(random 24)
TIMEZONE=Asia/Kabul
BACKUP_TIME=22:00
BACKUP_KEEP=14
HTTP_PORT=$HTTP_PORT
HTTPS_PORT=$HTTPS_PORT
EOF

dc() { docker compose -p "$PROJECT" -f "$ROOT/docker-compose.yml" --env-file "$ENV_FILE" "$@"; }
step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
fail() { echo "FAILED: $*" >&2; dc logs --tail 50 >&2 || true; exit 1; }
cleanup() { dc down -v --remove-orphans >/dev/null 2>&1 || true; rm -rf "$WORK"; }
trap cleanup EXIT

if [ "$BUILD" = 1 ]; then
  step "build images"
  dc build
fi

step "start the stack (migrations run on start)"
dc up -d --wait --no-build || fail "the stack did not become healthy"
dc logs backend > "$WORK/backend.log" 2>&1
grep -q "Running upgrade" "$WORK/backend.log" || fail "no migrations were applied on start"

step "first admin and reference data (docs/DEPLOYMENT.md)"
dc exec -T -e ADMIN_PASSWORD="$ADMIN_PASSWORD" backend \
  python -m app.cli create-admin --username admin --full-name "Smoke Admin"
dc exec -T backend python -m app.cli seed-reference

step "login page over HTTPS with the security headers"
headers="$(curl -sk -D - -o "$WORK/index.html" "$BASE/login")"
grep -q "^HTTP/[0-9.]* 200" <<<"$headers" || fail "login page: $(head -1 <<<"$headers")"
grep -qi "^content-security-policy: default-src 'self'" <<<"$headers" || fail "no CSP on the app"
grep -qi "^strict-transport-security:" <<<"$headers" || fail "no HSTS"
grep -q '<div id="root">' "$WORK/index.html" || fail "the login page is not the app"
curl -sk -o /dev/null -w "%{http_code}" "$BASE/students/1" | grep -q 200 || fail "SPA route"
curl -s -o /dev/null -w "%{http_code}" "http://localhost:${HTTP_PORT}/" | grep -q 308 ||
  fail "HTTP does not redirect to HTTPS"

step "sign in"
login="$(curl -sk -D "$WORK/login-headers" -X POST "$BASE/api/v1/auth/login" \
  -H 'Content-Type: application/json' \
  -d "{\"username\":\"admin\",\"password\":\"$ADMIN_PASSWORD\"}")"
token="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["access_token"])' "$login")" ||
  fail "sign-in"
grep -qi "^set-cookie: refresh_token=.*; Secure" "$WORK/login-headers" || fail "cookie not Secure"

step "no route to the internet from the API"
dc exec -T backend python -c "
import urllib.request, sys
try:
    urllib.request.urlopen('https://example.com', timeout=5)
except OSError:
    sys.exit(0)
sys.exit('the backend can reach the internet')" || fail "the backend network is not internal"

step "backup from the System page's endpoint"
backup="$(curl -sk -X POST "$BASE/api/v1/system/backups" -H "Authorization: Bearer $token")"
python3 -c 'import json,sys; b=json.loads(sys.argv[1]); sys.exit(b["status"] != "ok" and b["message"])' \
  "$backup" || fail "backup: $backup"

step "deployment smoke test passed"
