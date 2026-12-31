#!/bin/sh
# On the computer where the app ran until now: saves its data in the format restore.sh reads.
set -eu
umask 077
cd "$(dirname "$0")/.."
to=backups/$(date +%Y-%m-%d_%H%M%S)
mkdir -p "$to"
docker compose exec -T db sh -c 'pg_dump --format=custom --no-owner -U "$POSTGRES_USER" "$POSTGRES_DB"' >"$to/db.dump"
docker compose exec -T api tar -czf - -C /app/storage . >"$to/files.tar.gz"
echo "$to"
