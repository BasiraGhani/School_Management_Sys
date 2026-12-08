#!/bin/sh
# Entry point of the backend image (P9-04).
#   serve           apply the database migrations, then run the API (the default)
#   scheduled-backup  take a backup every day at BACKUP_TIME (the `backup` service)
#   anything else   run it, e.g. `python -m app.cli create-admin ...`
set -eu

case "${1:-serve}" in
  serve)
    echo "Applying database migrations..."
    alembic upgrade head
    # One process: the sign-in rate limits and the backup lock live in it (D-076, D-077).
    # The API is reached only through the reverse proxy on the compose network, whose
    # X-Forwarded-For gives the real client address (rate limits, audit log).
    exec uvicorn app.main:app \
      --host 0.0.0.0 --port 8000 \
      --proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-*}" \
      --no-access-log --no-server-header
    ;;
  scheduled-backup)
    exec scheduled-backup.sh
    ;;
  *)
    exec "$@"
    ;;
esac
