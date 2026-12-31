#!/bin/sh
# On the server: replaces ALL data with a backup. usage: deploy/restore.sh backups/2027-01-15_040000
set -eu
cd "$(dirname "$0")/.."
from=${1:?usage: deploy/restore.sh backups/NAME}
[ -f "$from/db.dump" ] && [ -f "$from/files.tar.gz" ] || { echo "Not a backup: $from" >&2; exit 1; }
from=$(cd "$from" && pwd)
dc="docker compose --env-file ${ENV_FILE:-.env} -f docker-compose.prod.yml"

printf 'This replaces all data on this server with %s. Type yes: ' "$from"
read -r answer
[ "$answer" = yes ] || exit 1

echo "Backing up the current data first"
$dc run --rm --no-deps -T backup sh /deploy/backup.sh once </dev/null
$dc stop api mailbox
trap '$dc up -d' EXIT # whatever happens, start the app again
# Into a new database first: if that fails, the current one is untouched.
$dc exec -T db sh -c 'psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres -c "drop database if exists restoring" -c "create database restoring"
  pg_restore --no-owner --exit-on-error -U "$POSTGRES_USER" -d restoring' <"$from/db.dump"
$dc exec -T db sh -c 'psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres \
  -c "drop database \"$POSTGRES_DB\" with (force)" -c "alter database restoring rename to \"$POSTGRES_DB\""' </dev/null
$dc run --rm --no-deps -T --user root --entrypoint sh api -c \
  'find storage -mindepth 1 -delete && tar -xzf - -C storage && chown -R app:app storage' <"$from/files.tar.gz"
echo "Restored."
