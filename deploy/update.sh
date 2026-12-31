#!/bin/sh
# On the server: back up, get the newest version from GitHub and start it.
set -eu
cd "$(dirname "$0")/.."
dc="docker compose --env-file ${ENV_FILE:-.env} -f docker-compose.prod.yml"
$dc run --rm --no-deps -T backup sh /deploy/backup.sh once
git pull --ff-only
$dc up -d --build --wait
docker image prune -f >/dev/null
echo "Updated."
