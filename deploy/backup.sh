#!/bin/sh
# Runs in the backup container. "once" makes a backup now, "daily" makes one every night at 04:00.
# A backup is a folder with db.dump (the database) and files.tar.gz (invoices and menus).
set -eu
umask 077

once() {
  name=$(date +%Y-%m-%d_%H%M%S)
  part=/backups/.part-$name
  mkdir -p "$part"
  pg_dump --format=custom --no-owner --file="$part/db.dump"
  tar -czf "$part/files.tar.gz" -C /storage .
  mv "$part" "/backups/$name" # a folder without ".part" is complete
  echo "backup $name"
}

clean() {
  # Only folders this script names, and only after a new backup succeeded.
  find /backups -mindepth 1 -maxdepth 1 -type d \
    \( -name '20??-??-??_??????' -o -name '.part-20??-??-??_??????' \) \
    -mtime "+$KEEP_DAYS" -exec rm -r {} +
}

case "${1:-once}" in
once) once ;;
daily)
  while true; do
    now=$(date +%s)
    next=$(date -d "$(date +%Y-%m-%d) 04:00:00" +%s)
    [ "$next" -gt "$now" ] || next=$((next + 86400))
    sleep $((next - now))
    if (once); then clean; else echo "BACKUP FAILED" >&2; fi
  done
  ;;
*)
  echo "usage: backup.sh once|daily" >&2
  exit 2
  ;;
esac
