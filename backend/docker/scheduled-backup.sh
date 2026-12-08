#!/bin/sh
# Take a backup every day at BACKUP_TIME (HH:MM, in TZ, default 22:00) - NFR-REL-1.
# Each run is recorded on the System page as "Scheduled"; a failure is recorded there too.
set -u

at="${BACKUP_TIME:-22:00}"
case "$at" in
  [0-2][0-9]:[0-5][0-9]) ;;
  *) echo "BACKUP_TIME must be HH:MM, got '$at'" >&2; exit 2 ;;
esac

echo "Daily backup at $at ($(date +%Z))."
while true; do
  now=$(date +%s)
  next=$(date -d "today $at" +%s)
  if [ "$next" -le "$now" ]; then
    next=$(date -d "tomorrow $at" +%s)
  fi
  sleep $((next - now))
  python -m app.cli backup || echo "The backup failed; see the System page." >&2
done
