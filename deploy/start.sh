#!/bin/sh
set -eu
cd "$(dirname "$0")"

if ! docker info >/dev/null 2>&1; then
    echo "Start Docker with Linux containers, then run this launcher again." >&2
    exit 1
fi
if ! docker compose version >/dev/null 2>&1; then
    echo "Install Docker Compose 2.24 or later, then run this launcher again." >&2
    exit 1
fi
if ! docker image inspect "caliburn-app:@RELEASE_TAG@" >/dev/null 2>&1; then
    echo "Loading the Caliburn app image..."
    docker image load --input caliburn-app-linux-amd64.tar.gz
fi
docker compose up -d --wait
address=$(docker compose port app 8101)
printf '\nOpen Caliburn at http://%s/\n' "$address"
